"""Safe extraction of a GitHub tarball. Owner: Dev A.

The archive comes from a repository we do not trust. Nothing in it is ever executed;
this module only writes regular files under `dest`, within fixed limits.
"""

import shutil
import tarfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


class UnsafeArchiveError(Exception):
    """The archive tried something it must not, or broke a limit. Message is safe to show."""


@dataclass(frozen=True)
class Limits:
    max_files: int = 20_000
    max_total_bytes: int = 300 * 2**20
    max_file_bytes: int = 10 * 2**20  # bigger files are skipped, not extracted


def _safe_parts(name: str) -> tuple[str, ...]:
    if name.startswith("/") or "\\" in name or (len(name) > 1 and name[1] == ":"):
        raise UnsafeArchiveError("archive contains an absolute path")
    parts = tuple(p for p in PurePosixPath(name).parts if p not in ("", "."))
    if ".." in parts:
        raise UnsafeArchiveError("archive contains a path outside the repository")
    return parts


def extract(archive: Path, dest: Path, limits: Limits = Limits()) -> Path:
    """Extract `archive` (.tar.gz) into `dest` and return the repository root folder.

    GitHub tarballs hold one top-level folder (owner-repo-sha/); that folder is returned,
    so scanners see paths relative to the repository root.
    Symlinks, hard links and device files are skipped. `..` or absolute paths abort.
    """
    dest = dest.resolve()
    files = 0
    total = 0
    tops: set[str] = set()
    try:
        tar = tarfile.open(archive, mode="r:gz")
    except (tarfile.TarError, OSError) as exc:
        raise UnsafeArchiveError("archive could not be read") from exc

    with tar:
        try:
            for member in tar:
                parts = _safe_parts(member.name)
                if not parts or member.name == "pax_global_header":
                    continue
                tops.add(parts[0])
                target = dest.joinpath(*parts)
                if not target.resolve().is_relative_to(dest):
                    raise UnsafeArchiveError("archive contains a path outside the repository")

                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                if not member.isfile():
                    continue  # symlink, hard link, device, fifo: never created
                if member.size > limits.max_file_bytes:
                    continue
                files += 1
                total += member.size
                if files > limits.max_files:
                    raise UnsafeArchiveError(f"repository has more than {limits.max_files} files")
                if total > limits.max_total_bytes:
                    mb = limits.max_total_bytes // 2**20
                    raise UnsafeArchiveError(f"repository is larger than {mb} MB")

                target.parent.mkdir(parents=True, exist_ok=True)
                source = tar.extractfile(member)
                if source is None:
                    continue
                with source, target.open("wb") as out:
                    shutil.copyfileobj(source, out)
                target.chmod(0o600)
        except (tarfile.TarError, EOFError, OSError) as exc:
            raise UnsafeArchiveError("archive could not be read") from exc

    if len(tops) != 1:
        raise UnsafeArchiveError("archive does not have a single top-level folder")
    root = dest / tops.pop()
    if not root.is_dir():
        raise UnsafeArchiveError("archive does not have a single top-level folder")
    return root
