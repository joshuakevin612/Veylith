from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Finding, Repository, Scan, User
from app.services import github
from tests.api.helpers import make_repo, make_user, sign_in

HEAD = "f" * 40


def _done_scan(db: Session, repo: Repository, sha: str, high: int, day: int) -> Scan:
    at = datetime(2026, 11, day, tzinfo=UTC)
    scan = Scan(
        repository_id=repo.id,
        commit_sha=sha,
        branch="main",
        trigger="push",
        status="done",
        score=100 - 10 * high,
        high=high,
        started_at=at,
        finished_at=at,
    )
    db.add(scan)
    db.flush()
    return scan


def _finding(db: Session, scan: Scan, fp: str, severity: str, state: str) -> None:
    db.add(
        Finding(
            scan_id=scan.id,
            repository_id=scan.repository_id,
            scanner="sast",
            rule_id="r",
            severity=severity,
            title="t",
            file_path=f"{fp}.py",
            line=1,
            snippet="s",
            remediation="r",
            fingerprint=fp,
            state=state,
        )
    )


@pytest.fixture
def world(db: Session, monkeypatch: pytest.MonkeyPatch) -> dict:
    monkeypatch.setattr(github, "branch_head", lambda *_: HEAD)
    alice, bob = make_user(db, 1, "alice"), make_user(db, 2, "bob")
    repo = make_repo(db, alice)
    first = _done_scan(db, repo, "1" * 40, high=2, day=1)
    second = _done_scan(db, repo, HEAD, high=1, day=8)
    _finding(db, first, "a", "high", "new")
    _finding(db, second, "b", "high", "existing")
    _finding(db, second, "c", "low", "fixed")
    _finding(db, second, "d", "critical", "new")
    db.commit()
    return {"alice": alice, "bob": bob, "repo": repo, "first": first, "second": second}


def test_findings_are_from_latest_done_scan_and_include_fixed(
    client: TestClient, world: dict
) -> None:
    sign_in(client, world["alice"])
    rows = client.get(f"/api/repos/{world['repo'].id}/findings").json()
    assert [(f["fingerprint"], f["state"]) for f in rows] == [
        ("d", "new"),
        ("b", "existing"),
        ("c", "fixed"),
    ]
    only_fixed = client.get(f"/api/repos/{world['repo'].id}/findings?state=fixed").json()
    assert [f["fingerprint"] for f in only_fixed] == ["c"]
    assert client.get(f"/api/repos/{world['repo'].id}/findings?severity=bogus").status_code == 422


def test_trends_oldest_first_and_scans_newest_first(client: TestClient, world: dict) -> None:
    sign_in(client, world["alice"])
    repo_id = world["repo"].id
    trends = client.get(f"/api/repos/{repo_id}/trends").json()
    assert [t["scan_id"] for t in trends] == [world["first"].id, world["second"].id]
    assert trends[0]["score"] == 80
    scans = client.get(f"/api/repos/{repo_id}/scans").json()
    assert [s["id"] for s in scans] == [world["second"].id, world["first"].id]
    assert client.get(f"/api/scans/{world['first'].id}").json()["commit_sha"] == "1" * 40


def test_summary(client: TestClient, world: dict, db: Session) -> None:
    sign_in(client, world["alice"])
    other = make_repo(db, world["alice"], github_repo_id=200, full_name="octo/b", hook_id=10)
    _done_scan(db, other, "e" * 40, high=4, day=9)
    db.commit()
    body = client.get("/api/dashboard/summary").json()
    assert body == {
        "repositories": 2,
        "score": 60,
        "counts": {"critical": 0, "high": 5, "medium": 0, "low": 0},
    }


def test_summary_empty(client: TestClient, db: Session) -> None:
    sign_in(client, make_user(db))
    body = client.get("/api/dashboard/summary").json()
    assert body["repositories"] == 0 and body["score"] is None


def test_other_user_sees_nothing(client: TestClient, world: dict) -> None:
    sign_in(client, world["bob"])
    repo_id = world["repo"].id
    for path in ["", "/findings", "/trends", "/scans"]:
        assert client.get(f"/api/repos/{repo_id}{path}").status_code == 404, path
    assert client.get(f"/api/scans/{world['first'].id}").status_code == 404
    assert client.post(f"/api/repos/{repo_id}/scan").status_code == 404
    assert client.get("/api/dashboard/summary").json()["repositories"] == 0


def test_manual_scan_queues_once_then_cools_down(
    client: TestClient, world: dict, db: Session
) -> None:
    sign_in(client, world["alice"])
    repo_id = world["repo"].id
    first = client.post(f"/api/repos/{repo_id}/scan")
    assert first.status_code == 202
    assert (first.json()["status"], first.json()["trigger"]) == ("queued", "manual")
    again = client.post(f"/api/repos/{repo_id}/scan")
    assert again.json()["id"] == first.json()["id"]  # still queued: same scan back

    scan = db.get(Scan, first.json()["id"])
    scan.status = "done"
    db.commit()
    assert client.post(f"/api/repos/{repo_id}/scan").status_code == 429
    scan.created_at = datetime.now(UTC) - timedelta(minutes=2)
    db.commit()
    assert client.post(f"/api/repos/{repo_id}/scan").status_code == 202


def test_catch_up_queues_missed_push(
    client: TestClient, world: dict, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(github, "branch_head", lambda *_: "9" * 40)
    sign_in(client, world["alice"])
    body = client.get("/api/repos").json()
    assert body[0]["last_scan"]["commit_sha"] == "9" * 40
    assert body[0]["last_scan"]["status"] == "queued"
    client.get("/api/repos")  # throttled: no second check, no second scan
    assert len(db.scalars(select(Scan).where(Scan.status == "queued")).all()) == 1


def test_catch_up_does_nothing_when_up_to_date(
    client: TestClient, world: dict, db: Session
) -> None:
    sign_in(client, world["alice"])
    client.get("/api/repos")
    assert db.scalar(select(Scan).where(Scan.status == "queued")) is None
    assert isinstance(world["alice"], User)
