import io
import tarfile
from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import worker
from app.models import Finding, Scan
from app.services import github
from app.services.scans import queue_scan
from app.services.scoring import classify, grade, score
from tests.api.helpers import make_repo, make_user


def _finding(fp: str, severity: str = "high", path: str = "app.py") -> dict:
    return {
        "scanner": "sast",
        "rule_id": "py-eval",
        "severity": severity,
        "title": "eval",
        "file_path": path,
        "line": 1,
        "snippet": "eval(x)",
        "remediation": "Do not.",
        "fingerprint": fp,
    }


@pytest.fixture
def env(db: Session, monkeypatch: pytest.MonkeyPatch) -> dict:
    """A connected repo, a fake GitHub tarball, and a controllable scanner."""
    state: dict = {"findings": [], "seen_root": None, "raise": None}

    def download(token: str, full_name: str, sha: str, dest: Path, max_bytes: int) -> None:
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            data = b"print('hello')\n"
            info = tarfile.TarInfo(f"octo-app-{sha[:7]}/app.py")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        dest.write_bytes(buf.getvalue())

    def runner(root: Path) -> list[dict]:
        state["seen_root"] = root.name
        assert (root / "app.py").exists()
        if state["raise"]:
            raise state["raise"]
        return state["findings"]

    monkeypatch.setattr(github, "download_tarball", download)
    monkeypatch.setattr(worker, "SCAN_RUNNER", runner)
    state["repo"] = make_repo(db, make_user(db))
    return state


def _run(db: Session, env: dict, sha: str) -> Scan:
    scan = queue_scan(db, env["repo"], sha, "main", "push")
    db.commit()
    make_session: Callable[[], Session] = lambda: db  # noqa: E731
    assert worker.run_once(make_session) is True
    db.expire_all()
    return db.get(Scan, scan.id)


def _states(db: Session, scan: Scan) -> list[tuple[str, str]]:
    rows = db.scalars(select(Finding).where(Finding.scan_id == scan.id).order_by(Finding.id))
    return [(f.fingerprint, f.state) for f in rows]


def test_scan_moves_queued_to_done_with_score(db: Session, env: dict) -> None:
    env["findings"] = [_finding("f1", "critical"), _finding("f2", "low")]
    scan = _run(db, env, "a" * 40)
    assert scan.status == "done"
    assert env["seen_root"] == "octo-app-aaaaaaa"  # the top folder, not the temp dir
    assert (scan.critical, scan.high, scan.medium, scan.low) == (1, 0, 0, 1)
    assert scan.score == 74
    assert scan.started_at and scan.finished_at
    assert _states(db, scan) == [("f1", "new"), ("f2", "new")]


def test_second_scan_marks_new_existing_and_fixed(db: Session, env: dict) -> None:
    env["findings"] = [_finding("f1"), _finding("f2")]
    _run(db, env, "a" * 40)
    env["findings"] = [_finding("f2"), _finding("f3")]
    scan = _run(db, env, "b" * 40)
    assert _states(db, scan) == [("f2", "existing"), ("f3", "new"), ("f1", "fixed")]
    assert scan.high == 2  # fixed ones are not counted
    env["findings"] = [_finding("f2"), _finding("f3")]
    third = _run(db, env, "c" * 40)
    assert _states(db, third) == [("f2", "existing"), ("f3", "existing")]


def test_failure_is_never_clean(db: Session, env: dict) -> None:
    env["raise"] = RuntimeError("leaked content: password=hunter2")
    scan = _run(db, env, "a" * 40)
    assert scan.status == "failed"
    assert scan.score is None
    assert "hunter2" not in scan.error
    assert db.scalar(select(Finding)) is None


def test_download_error_marks_failed(
    db: Session, env: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_args: object) -> None:
        raise github.TooLargeError("repository archive is over 100 MB")

    monkeypatch.setattr(github, "download_tarball", broken)
    scan = _run(db, env, "a" * 40)
    assert (scan.status, scan.error) == ("failed", "repository archive is over 100 MB")


def test_empty_queue(db: Session) -> None:
    assert worker.run_once(lambda: db) is False


def test_scoring_rules() -> None:
    assert score({"critical": 1, "high": 1, "medium": 1, "low": 1}) == 60
    assert score({"critical": 9}) == 0
    assert [grade(v) for v in (95, 85, 75, 65, 10)] == ["A", "B", "C", "D", "F"]
    states, gone = classify(["x", "x", "y"], ["x", "x", "x", "z"])
    assert states == ["existing", "existing", "new"]
    assert gone == {"x": 1, "z": 1}
