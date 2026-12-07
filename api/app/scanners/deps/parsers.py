"""Read pinned dependencies from package-lock.json, yarn.lock, pnpm-lock.yaml, requirements*.txt,
poetry.lock, uv.lock and go.mod."""

import json
import logging
import re
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import yaml

from app.scanners.files import LINE_BREAK, read_text, walk_files

logger = logging.getLogger(__name__)

MAX_LOCKFILE_BYTES = 20_000_000
_YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


@dataclass(frozen=True)
class Package:
    ecosystem: str  # OSV ecosystem name: "npm", "PyPI" or "Go"
    name: str
    version: str


@dataclass(frozen=True)
class Dependency:
    package: Package
    file_path: str
    line: int | None


def normalise_pypi(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


_JSON_KEY = re.compile(r'\s*"([^"]+)"\s*:\s*\{')


def parse_package_lock(text: str) -> Iterator[tuple[Package, int | None]]:
    data = json.loads(text)
    lines: dict[str, int] = {}
    for number, line in enumerate(LINE_BREAK.split(text), start=1):
        if match := _JSON_KEY.match(line):
            lines.setdefault(match[1], number)

    if "packages" in data:  # lockfile version 2 and 3
        for key, info in data["packages"].items():
            if "node_modules/" not in key or info.get("link") or not info.get("version"):
                continue
            name = info.get("name") or key.rsplit("node_modules/", 1)[1]
            yield Package("npm", name, info["version"]), lines.get(key)
        return

    stack = [data.get("dependencies", {})]  # lockfile version 1
    while stack:
        for name, info in stack.pop().items():
            if info.get("version"):
                yield Package("npm", name, info["version"]), lines.get(name)
            stack.append(info.get("dependencies", {}))


_PIN = re.compile(
    r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*===?\s*([A-Za-z0-9][A-Za-z0-9.+!_-]*)"
    r"(?=\s|;|#|\\|$)"
)


def parse_requirements(text: str) -> Iterator[tuple[Package, int | None]]:
    for number, line in enumerate(LINE_BREAK.split(text), start=1):
        if len(line) < 500 and (match := _PIN.match(line)):
            yield Package("PyPI", normalise_pypi(match[1]), match[2]), number


def parse_poetry_lock(text: str) -> Iterator[tuple[Package, int | None]]:
    lines: dict[str, int] = {}
    for number, line in enumerate(LINE_BREAK.split(text), start=1):
        if line.startswith('name = "'):
            lines.setdefault(line.split('"')[1], number)
    for item in tomllib.loads(text).get("package", []):
        name, version = item.get("name"), item.get("version")
        if name and version:
            yield Package("PyPI", normalise_pypi(name), version), lines.get(name)


def _npm_registry_name(spec: str) -> str | None:
    """The npm package a 'name@range' spec installs; None for file, link, git and workspace specs.

    Handles yarn aliases ("alias@npm:real@^1.0.0") and scoped names.
    """
    name, alias, target = spec.partition("@npm:")
    if alias:
        real, at, _ = target.rpartition("@")
        return real if at and real else (name or None)
    at = spec.rfind("@")
    if at <= 0:
        return None
    name, spec_range = spec[:at], spec[at + 1 :]
    if ":" in name or any(char in spec_range for char in ":/#"):  # "foo@patch:..." and friends
        return None
    return name


def parse_yarn_classic(text: str) -> Iterator[tuple[Package, int | None]]:
    """yarn.lock v1: a header line per entry, then an indented 'version "x"' line."""
    name: str | None = None
    header: int | None = None
    for number, line in enumerate(LINE_BREAK.split(text), start=1):
        if not line or line[0] in " \t#":
            if name and (match := _CLASSIC_VERSION.fullmatch(line)):
                yield Package("npm", name, match[1]), header
                name = None
            continue
        name = None
        if line.endswith(":"):
            first = line[:-1].split(",", 1)[0].strip().strip('"')
            name = _npm_registry_name(first)
            header = number


_CLASSIC_VERSION = re.compile(r'  version "([^"]+)"')


def parse_yarn_berry(text: str) -> Iterator[tuple[Package, int | None]]:
    """yarn.lock v2 and later: YAML, keyed by descriptors such as 'name@npm:^1.0.0'."""
    data = yaml.load(text, Loader=_YAML_LOADER)  # noqa: S506 - CSafeLoader / SafeLoader
    if not isinstance(data, dict):
        return
    lines: dict[str, int] = {}
    for number, line in enumerate(LINE_BREAK.split(text), start=1):
        if line and not line[0].isspace() and line[0] != "#" and line.endswith(":"):
            lines.setdefault(line[:-1].strip('"'), number)
    for key, info in data.items():
        if not isinstance(key, str) or not isinstance(info, dict):
            continue
        version = info.get("version")
        if not version or info.get("linkType") == "soft":
            continue
        name = _npm_registry_name(key.split(",", 1)[0].strip().strip('"'))
        if name:
            yield Package("npm", name, str(version)), lines.get(key)


def parse_yarn_lock(text: str) -> Iterator[tuple[Package, int | None]]:
    if re.search(r"^__metadata:", text, re.MULTILINE):
        yield from parse_yarn_berry(text)
    else:
        yield from parse_yarn_classic(text)


_SEMVER = re.compile(r"\d+\.\d+\.\d+[0-9A-Za-z.+-]*")


def _pnpm_key(key: str) -> tuple[str, str] | None:
    """(name, version) from a pnpm packages key.

    Formats: /name/1.0.0_peer (v5), /name@1.0.0(peer) (v6), name@1.0.0(peer) (v9).
    """
    body = key[1:] if key.startswith("/") else key
    body = body.split("(", 1)[0]
    head, _, tail = body.rpartition("/")
    if key.startswith("/") and head:
        version = tail.split("_", 1)[0]
        if _SEMVER.fullmatch(version):
            return head, version
    name, _, version = body.rpartition("@")
    if name and _SEMVER.fullmatch(version):
        return name, version
    return None


def parse_pnpm_lock(text: str) -> Iterator[tuple[Package, int | None]]:
    data = yaml.load(text, Loader=_YAML_LOADER)  # noqa: S506 - CSafeLoader / SafeLoader
    packages = data.get("packages") if isinstance(data, dict) else None
    if not isinstance(packages, dict):
        return
    lines: dict[str, int] = {}
    for number, line in enumerate(LINE_BREAK.split(text), start=1):
        if line.startswith("  ") and not line.startswith("   ") and line.endswith(":"):
            lines.setdefault(line[2:-1].strip("'\""), number)
    for key in packages:
        if isinstance(key, str) and (found := _pnpm_key(key)):
            yield Package("npm", *found), lines.get(key)


def parse_uv_lock(text: str) -> Iterator[tuple[Package, int | None]]:
    lines: dict[str, int] = {}
    for number, line in enumerate(LINE_BREAK.split(text), start=1):
        if line.startswith('name = "'):
            lines.setdefault(line.split('"')[1], number)
    for item in tomllib.loads(text).get("package", []):
        source, name, version = item.get("source"), item.get("name"), item.get("version")
        # Editable, virtual, path and git sources have no registry version.
        if isinstance(source, dict) and "registry" in source and name and version:
            yield Package("PyPI", normalise_pypi(name), version), lines.get(name)


def _go_version(version: str) -> str:
    """OSV lists Go versions without the leading 'v'; '+incompatible' is kept as written."""
    return version.removeprefix("v")


def parse_go_mod(text: str) -> Iterator[tuple[Package, int | None]]:
    requires: list[tuple[str, str, int]] = []
    # (module, version or None) -> (replacement module, version); version None means a local path.
    replaces: dict[tuple[str, str | None], tuple[str, str | None]] = {}
    block: str | None = None
    for number, raw in enumerate(LINE_BREAK.split(text), start=1):
        line = raw.split("//", 1)[0].strip()
        if not line:
            continue
        if line.endswith("("):
            block = line[:-1].strip()
            continue
        if block is not None:
            if line == ")":
                block = None
                continue
            directive, body = block, line
        else:
            parts = line.split(None, 1)
            directive, body = parts[0], (parts[1] if len(parts) > 1 else "")
        if directive == "require":
            words = body.split()
            if len(words) >= 2:
                requires.append((words[0].strip('"'), _go_version(words[1]), number))
        elif directive == "replace":
            old, arrow, new = body.partition("=>")
            old_words, new_words = old.split(), new.split()
            if arrow and old_words and new_words:
                old_key = (
                    old_words[0].strip('"'),
                    _go_version(old_words[1]) if len(old_words) > 1 else None,
                )
                new_version = _go_version(new_words[1]) if len(new_words) > 1 else None
                replaces[old_key] = (new_words[0].strip('"'), new_version)

    for path, version, number in requires:
        target = replaces.get((path, version)) or replaces.get((path, None))
        if target is None:
            yield Package("Go", path, version), number
        elif target[1] is not None:  # a local path replacement has no version to scan
            yield Package("Go", target[0], target[1]), number


def _parser_for(name: str):
    if name == "package-lock.json":
        return parse_package_lock
    if name == "yarn.lock":
        return parse_yarn_lock
    if name == "pnpm-lock.yaml":
        return parse_pnpm_lock
    if name == "poetry.lock":
        return parse_poetry_lock
    if name == "uv.lock":
        return parse_uv_lock
    if name == "go.mod":
        return parse_go_mod
    if name.startswith("requirements") and name.endswith(".txt"):
        return parse_requirements
    return None


def collect_packages(repo_dir: Path) -> list[Dependency]:
    found: dict[tuple[str, Package], Dependency] = {}
    for full, relative in walk_files(repo_dir, MAX_LOCKFILE_BYTES):
        parser = _parser_for(full.name)
        if parser is None or (text := read_text(full)) is None:
            continue
        try:
            for package, line in parser(text):
                found.setdefault((relative, package), Dependency(package, relative, line))
        except Exception:
            logger.warning("could not parse a dependency file: %r", relative)
    return list(found.values())
