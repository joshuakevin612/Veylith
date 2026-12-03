"""Read pinned dependencies from package-lock.json, requirements*.txt and poetry.lock."""

import json
import logging
import re
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from app.scanners.files import LINE_BREAK, read_text, walk_files

logger = logging.getLogger(__name__)

MAX_LOCKFILE_BYTES = 20_000_000


@dataclass(frozen=True)
class Package:
    ecosystem: str  # OSV ecosystem name: "npm" or "PyPI"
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


def _parser_for(name: str):
    if name == "package-lock.json":
        return parse_package_lock
    if name == "poetry.lock":
        return parse_poetry_lock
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
