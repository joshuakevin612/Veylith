"""Confidence and triage (H2): decisions per fingerprint, counts, score, ownership."""

import io
import tarfile
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import worker
from app.models import Finding, FindingTriage, Scan
from app.services import github
from app.services.scans import queue_scan
from tests.api.helpers import make_repo, make_user, sign_in


def _raw(fp: str, severity: str = "high", **extra) -> dict:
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
        **extra,
    }


@pytest.fixture
def env(db: Session, client: TestClient, monkeypatch: pytest.MonkeyPatch) -> dict:
    state: dict = {"findings": []}

    def download(token: str, full_name: str, sha: str, dest: Path, max_bytes: int) -> None:
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            info = tarfile.TarInfo(f"octo-app-{sha[:7]}/app.py")
            info.size = 1
            tar.addfile(info, io.BytesIO(b"x"))
        dest.write_bytes(buf.getvalue())

    monkeypatch.setattr(github, "download_tarball", download)
    monkeypatch.setattr(worker, "SCAN_RUNNER", lambda _root: state["findings"])
    alice, bob = make_user(db, 1, "alice"), make_user(db, 2, "bob")
    state["repo"] = make_repo(db, alice)
    state["bob_repo"] = make_repo(db, bob, github_repo_id=200, full_name="bob/app", hook_id=10)
    state["bob"] = bob
    sign_in(client, alice)
    return state


def _run(db: Session, env: dict, sha: str, branch: str, findings: list[dict]) -> Scan:
    env["findings"] = findings
    scan = queue_scan(db, env["repo"], sha, branch, "push")
    db.commit()
    make_session: Callable[[], Session] = lambda: db  # noqa: E731
    assert worker.run_once(make_session) is True
    db.expire_all()
    return db.get(Scan, scan.id)


def _ids(db: Session, scan: Scan, fp: str) -> list[int]:
    return list(
        db.scalars(select(Finding.id).where(Finding.scan_id == scan.id, Finding.fingerprint == fp))
    )


def test_confidence_defaults_to_medium_and_is_stored(db: Session, env: dict) -> None:
    scan = _run(db, env, "1" * 40, "main", [_raw("a"), _raw("b", confidence="low")])
    rows = {f.fingerprint: f.confidence for f in db.scalars(select(Finding))}
    assert rows == {"a": "medium", "b": "low"}
    assert scan.high == 2


def test_triage_removes_from_counts_and_survives_rescans(
    client: TestClient, db: Session, env: dict
) -> None:
    repo = env["repo"]
    first = _run(db, env, "1" * 40, "main", [_raw("a"), _raw("a"), _raw("b", "medium")])
    feature = _run(db, env, "2" * 40, "feature", [_raw("a")])
    assert (first.high, first.medium, first.score) == (2, 1, 76)

    # Triage one location: the whole problem (fingerprint) is covered.
    one = _ids(db, first, "a")[0]
    r = client.put(
        f"/api/repos/{repo.id}/triage",
        json={"finding_ids": [one], "status": "false_positive", "note": "test data"},
    )
    assert r.status_code == 200
    (out,) = r.json()
    assert out["triage"]["status"] == "false_positive"
    assert out["triage"]["note"] == "test data"
    assert out["confidence"] == "medium"

    # The latest scan of every branch is recomputed.
    db.expire_all()
    first, feature = db.get(Scan, first.id), db.get(Scan, feature.id)
    assert (first.high, first.medium, first.score) == (0, 1, 96)
    assert (feature.high, feature.score) == (0, 100)
    assert client.get(f"/api/repos/{repo.id}").json()["score"] == 96

    findings = client.get(f"/api/repos/{repo.id}/findings").json()
    assert {f["fingerprint"]: bool(f["triage"]) for f in findings} == {"a": True, "b": False}

    # A rescan keeps the decision.
    rescan = _run(db, env, "3" * 40, "main", [_raw("a"), _raw("b", "medium")])
    assert (rescan.high, rescan.medium) == (0, 1)

    # Undo puts it back in the counts of the latest scan only.
    r = client.request(
        "DELETE", f"/api/repos/{repo.id}/triage", json={"finding_ids": _ids(db, rescan, "a")}
    )
    assert r.status_code == 200
    assert r.json()[0]["triage"] is None
    db.expire_all()
    assert db.get(Scan, rescan.id).high == 1
    assert db.get(Scan, first.id).high == 0  # older trend point untouched
    assert db.scalar(select(FindingTriage)) is None


def test_triage_a_whole_group_and_update_it(client: TestClient, db: Session, env: dict) -> None:
    scan = _run(db, env, "1" * 40, "main", [_raw("a"), _raw("b")])
    ids = _ids(db, scan, "a") + _ids(db, scan, "b")
    url = f"/api/repos/{env['repo'].id}/triage"
    assert client.put(url, json={"finding_ids": ids, "status": "ignored"}).status_code == 200
    r = client.put(url, json={"finding_ids": ids, "status": "false_positive"})
    assert [f["triage"]["status"] for f in r.json()] == ["false_positive"] * 2
    assert len(list(db.scalars(select(FindingTriage)))) == 2


def test_cannot_triage_another_users_findings(client: TestClient, db: Session, env: dict) -> None:
    scan = _run(db, env, "1" * 40, "main", [_raw("a")])
    alice_finding = _ids(db, scan, "a")[0]
    bob_repo = env["bob_repo"]
    bob_scan = Scan(repository_id=bob_repo.id, commit_sha="9" * 40, branch="main", trigger="push")
    db.add(bob_scan)
    db.flush()
    bob_finding = Finding(scan_id=bob_scan.id, repository_id=bob_repo.id, state="new", **_raw("z"))
    db.add(bob_finding)
    db.commit()

    body = {"finding_ids": [bob_finding.id], "status": "ignored"}
    # Bob's repo through Alice's session.
    assert client.put(f"/api/repos/{bob_repo.id}/triage", json=body).status_code == 404
    # Bob's finding through Alice's repo.
    assert client.put(f"/api/repos/{env['repo'].id}/triage", json=body).status_code == 404
    # Mixed: one valid and one foreign ID changes nothing.
    body["finding_ids"] = [alice_finding, bob_finding.id]
    assert client.put(f"/api/repos/{env['repo'].id}/triage", json=body).status_code == 404
    assert db.scalar(select(FindingTriage)) is None

    clear = {"finding_ids": [bob_finding.id]}
    r = client.request("DELETE", f"/api/repos/{env['repo'].id}/triage", json=clear)
    assert r.status_code == 404


def test_triage_body_is_validated(client: TestClient, db: Session, env: dict) -> None:
    url = f"/api/repos/{env['repo'].id}/triage"
    assert client.put(url, json={"finding_ids": [], "status": "ignored"}).status_code == 422
    assert client.put(url, json={"finding_ids": [1], "status": "fixed"}).status_code == 422
    too_many = {"finding_ids": list(range(501)), "status": "ignored"}
    assert client.put(url, json=too_many).status_code == 422


def test_triage_needs_sign_in(client: TestClient, db: Session, env: dict) -> None:
    client.cookies.clear()
    body = {"finding_ids": [1], "status": "ignored"}
    assert client.put(f"/api/repos/{env['repo'].id}/triage", json=body).status_code == 401
