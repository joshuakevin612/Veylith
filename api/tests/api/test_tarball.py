import io
import tarfile
from pathlib import Path

import pytest

from app.services.tarball import Limits, UnsafeArchiveError, extract


def _tar(path: Path, entries: list[tuple[str, bytes | None, bytes]]) -> Path:
    """entries: (name, content or None for dir, type)."""
    with tarfile.open(path, "w:gz") as tar:
        for name, content, kind in entries:
            info = tarfile.TarInfo(name)
            info.type = kind
            if kind == tarfile.SYMTYPE or kind == tarfile.LNKTYPE:
                info.linkname = "/etc/passwd"
                tar.addfile(info)
            elif content is None:
                info.type = tarfile.DIRTYPE
                tar.addfile(info)
            else:
                info.size = len(content)
                tar.addfile(info, io.BytesIO(content))
    return path


def test_returns_single_top_folder(tmp_path: Path) -> None:
    archive = _tar(
        tmp_path / "a.tgz",
        [
            ("octo-app-abc/", None, tarfile.DIRTYPE),
            ("octo-app-abc/app/main.py", b"print('hi')\n", tarfile.REGTYPE),
        ],
    )
    root = extract(archive, tmp_path / "out")
    assert root.name == "octo-app-abc"
    assert (root / "app" / "main.py").read_text() == "print('hi')\n"


@pytest.mark.parametrize("name", ["top/../../evil.txt", "/etc/evil", "C:/evil", "top\\..\\evil"])
def test_rejects_escaping_paths(tmp_path: Path, name: str) -> None:
    archive = _tar(tmp_path / "a.tgz", [(name, b"x", tarfile.REGTYPE)])
    with pytest.raises(UnsafeArchiveError):
        extract(archive, tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists()


def test_skips_links(tmp_path: Path) -> None:
    archive = _tar(
        tmp_path / "a.tgz",
        [
            ("top/ok.txt", b"ok", tarfile.REGTYPE),
            ("top/sym", b"", tarfile.SYMTYPE),
            ("top/hard", b"", tarfile.LNKTYPE),
        ],
    )
    root = extract(archive, tmp_path / "out")
    assert sorted(p.name for p in root.iterdir()) == ["ok.txt"]


def test_skips_big_files_and_caps_total(tmp_path: Path) -> None:
    limits = Limits(max_files=10, max_total_bytes=50, max_file_bytes=20)
    archive = _tar(
        tmp_path / "a.tgz",
        [("top/big.bin", b"x" * 30, tarfile.REGTYPE), ("top/small", b"y", tarfile.REGTYPE)],
    )
    root = extract(archive, tmp_path / "out", limits)
    assert sorted(p.name for p in root.iterdir()) == ["small"]

    many = _tar(tmp_path / "b.tgz", [(f"top/f{i}", b"z" * 10, tarfile.REGTYPE) for i in range(6)])
    with pytest.raises(UnsafeArchiveError, match="larger than"):
        extract(many, tmp_path / "out2", limits)

    count = _tar(tmp_path / "c.tgz", [(f"top/f{i}", b"", tarfile.REGTYPE) for i in range(11)])
    with pytest.raises(UnsafeArchiveError, match="more than 10 files"):
        extract(count, tmp_path / "out3", limits)


def test_rejects_two_top_folders_and_garbage(tmp_path: Path) -> None:
    two = _tar(tmp_path / "a.tgz", [("a/x", b"1", tarfile.REGTYPE), ("b/y", b"2", tarfile.REGTYPE)])
    with pytest.raises(UnsafeArchiveError):
        extract(two, tmp_path / "out")
    junk = tmp_path / "junk.tgz"
    junk.write_bytes(b"not a tarball")
    with pytest.raises(UnsafeArchiveError):
        extract(junk, tmp_path / "out2")
