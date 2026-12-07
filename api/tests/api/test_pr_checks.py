"""PR status checks (H4): pending, then success or failure, only with the switch on."""

import io
import tarfile
from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app import worker
from app.models import FindingTriage, Scan
from app.services import github
from app.services.scans import queue_scan
from tests.api.helpers import FAKE_TOKEN, make_repo, make_user

SHA = "c" * 40


def _raw(fp: str, severity: str = "high", confidence: str = "medium") -> dict:
    return {
        "scanner": "sast",
        "rule_id": "py-eval",
        "severity": severity,
        "title": "eval",
        "file_path": f"{fp}.py",
        "line": 1,
        "snippet": "eval(x)",
        "remediation": "Do not.",
        "fingerprint": fp,
        "confidence": confidence,
    }


@pytest.fixture
def env(db: Session, monkeypatch: pytest.MonkeyPatch) -> dict:
    state: dict = {"findings": [], "statuses": [], "fail_download": False}

    def download(token: str, full_name: str, sha: str, dest: Path, max_bytes: int) -> None:
        if state["fail_download"]:
            raise github.GitHubError("download tarball failed: 500")
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            info = tarfile.TarInfo(f"octo-app-{sha[:7]}/app.py")
            info.size = 1
            tar.addfile(info, io.BytesIO(b"x"))
        dest.write_bytes(buf.getvalue())

    def create_status(token: str, full_name: str, sha: str, st: str, desc: str, url: str):
        assert token == FAKE_TOKEN
        state["statuses"].append((full_name, sha, st, desc, url))

    monkeypatch.setattr(github, "download_tarball", download)
    monkeypatch.setattr(github, "create_status", create_status)
    monkeypatch.setattr(worker, "SCAN_RUNNER", lambda _root: state["findings"])
    repo = make_repo(db, make_user(db))
    repo.scan_all_branches = True
    db.commit()
    state["repo"] = repo
    return state


def _run(db: Session, env: dict, findings: list[dict], sha: str = SHA, branch: str = "pr/x"):
    env["findings"] = findings
    env["statuses"].clear()
    scan = queue_scan(db, env["repo"], sha, branch, "push")
    db.commit()
    make_session: Callable[[], Session] = lambda: db  # noqa: E731
    worker.run_once(make_session)
    db.expire_all()
    return db.get(Scan, scan.id), [s[2] for s in env["statuses"]]


def test_new_high_finding_fails_the_check(db: Session, env: dict) -> None:
    scan, states = _run(db, env, [_raw("a")])
    assert states == ["pending", "failure"]
    (_, sha, _, desc, url) = env["statuses"][-1]
    assert sha == SHA
    assert desc == "1 new critical or high finding"
    assert url == f"http://localhost:3000/dashboard/repos/{env['repo'].id}?branch=pr%2Fx"


def test_existing_medium_low_confidence_and_triaged_do_not_fail(db: Session, env: dict) -> None:
    _run(db, env, [_raw("old")], sha="1" * 40)
    db.add(FindingTriage(repository_id=env["repo"].id, fingerprint="ignored", status="ignored"))
    db.commit()
    _, states = _run(
        db,
        env,
        [
            _raw("old"),  # existing, not new
            _raw("m", severity="medium"),
            _raw("lc", confidence="low"),
            _raw("ignored", severity="critical"),
        ],
        sha="2" * 40,
    )
    assert states == ["pending", "success"]
    assert env["statuses"][-1][3].startswith("No new critical or high findings")


def test_failed_scan_posts_error(db: Session, env: dict) -> None:
    env["fail_download"] = True
    scan, states = _run(db, env, [])
    assert scan.status == "failed"
    assert states == ["pending", "error"]


def test_no_statuses_without_the_switch(db: Session, env: dict) -> None:
    env["repo"].scan_all_branches = False
    db.commit()
    scan, states = _run(db, env, [_raw("a")], branch="main")
    assert scan.status == "done"
    assert states == []


def test_status_errors_never_fail_the_scan(
    db: Session, env: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_args: object) -> None:
        raise github.GitHubError("create status failed: 403")

    monkeypatch.setattr(github, "create_status", refuse)
    scan, _ = _run(db, env, [_raw("a")])
    assert scan.status == "done"
