"""Walk an extracted repository and yield the text files worth scanning.

Scanned code is only ever read as text. Symlinks and Windows junctions are never
followed, so a repository cannot point a scanner at files outside its own folder.
"""

import os
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

MAX_FILE_BYTES = 1_000_000
# Not str.splitlines(): it also breaks on characters that git does not count as lines.
LINE_BREAK = re.compile(r"\r\n|\r|\n")

SKIP_DIRS = {
    ".git",
    ".next",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    "vendor",
    "venv",
}

LOCKFILES = {
    "Cargo.lock",
    "Gemfile.lock",
    "Pipfile.lock",
    "composer.lock",
    "go.sum",
    "package-lock.json",
    "pnpm-lock.yaml",
    "poetry.lock",
    "uv.lock",
    "yarn.lock",
}


@dataclass(frozen=True)
class TextFile:
    path: str  # relative to the repo root, forward slashes
    name: str
    text: str


def _is_minified(name: str, text: str) -> bool:
    lower = name.lower()
    if lower.endswith((".min.js", ".min.css", ".map")):
        return True
    if lower.endswith((".js", ".css")):
        return len(text) / len(LINE_BREAK.split(text)) > 500
    return False


def iter_text_files(repo_dir: Path) -> Iterator[TextFile]:
    """Yield readable source files in a stable order, skipping noise and binaries."""
    for root, dirs, names in os.walk(repo_dir, followlinks=False):
        dirs[:] = sorted(
            d for d in dirs if d not in SKIP_DIRS and not os.path.isjunction(os.path.join(root, d))
        )
        for name in sorted(names):
            if name in LOCKFILES:
                continue
            full = Path(root) / name
            try:
                if full.is_symlink() or not full.is_file():
                    continue
                if full.stat().st_size > MAX_FILE_BYTES:
                    continue
                data = full.read_bytes()
            except OSError:
                continue
            if b"\0" in data[:8192]:
                continue
            text = data.decode("utf-8-sig", errors="replace")
            if _is_minified(name, text):
                continue
            relative = full.relative_to(repo_dir).as_posix()
            # File names need not be valid Unicode, but a finding has to be.
            safe_path = relative.encode("utf-8", "replace").decode("utf-8")
            yield TextFile(path=safe_path, name=name, text=text)
