"""Branch scanning (H1): webhooks, per-branch diff, retention, branch endpoints."""

import hashlib
import hmac
import io
import json
import tarfile
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.requests import Request

from app import worker
from app.config import get_settings
from app.models import Finding, Repository, Scan
from app.services import github, scans
from app.services.github import GitHubBranch, GitHubNotFoundError
from app.services.ratelimit import client_key
from app.services.scans import queue_scan
from tests.api.helpers import HOOK_SECRET, make_repo, make_user, sign_in

MAIN_SHA = "a" * 40
FEATURE_SHA = "b" * 40


# --- webhooks -------------------------------------------------------------------------


def _push(client: TestClient, ref: str, after: str = FEATURE_SHA, delivery: str = "d", **extra):
    body = json.dumps({"ref": ref, "after": after, "deleted": False, **extra}).encode()
    sig = "sha256=" + hmac.new(HOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
    return client.post(
        "/api/webhooks/github",
        content=body,
        headers={
            "X-GitHub-Hook-ID": "9",
            "X-GitHub-Event": "push",
            "X-GitHub-Delivery": delivery,
            "X-Hub-Signature-256": sig,
        },
    )


def test_other_branch_push_needs_the_switch(client: TestClient, db: Session) -> None:
    repo = make_repo(db, make_user(db))
    assert _push(client, "refs/heads/feature", delivery="d1").json() == {"status": "ignored"}
    assert db.scalar(select(Scan)) is None

    repo.scan_all_branches = True
    db.commit()
    assert _push(client, "refs/heads/feature", delivery="d2").json() == {"status": "queued"}
    scan = db.scalar(select(Scan))
    assert (scan.branch, scan.commit_sha, scan.trigger) == ("feature", FEATURE_SHA, "push")


def test_tags_and_deletions_stay_ignored_with_the_switch(client: TestClient, db: Session) -> None:
    repo = make_repo(db, make_user(db))
    repo.scan_all_branches = True
    db.commit()
    assert _push(client, "refs/tags/v1", delivery="d1").json() == {"status": "ignored"}
    assert _push(client, "refs/heads/old", "0" * 40, "d2").json() == {"status": "ignored"}
    assert _push(client, "refs/heads/x", delivery="d3", deleted=True).json() == {
        "status": "ignored"
    }
    assert _push(client, "refs/heads/", delivery="d4").json() == {"status": "ignored"}
    assert db.scalar(select(Scan)) is None


def test_same_commit_on_two_branches_gives_two_scans(client: TestClient, db: Session) -> None:
    repo = make_repo(db, make_user(db))
    repo.scan_all_branches = True
    db.commit()
    _push(client, "refs/heads/main", MAIN_SHA, "d1")
    _push(client, "refs/heads/copy", MAIN_SHA, "d2")
    _push(client, "refs/heads/copy", MAIN_SHA, "d3")  # duplicate of a queued scan
    assert sorted(db.scalars(select(Scan.branch))) == ["copy", "main"]


# --- worker: per-branch diff and retention ---------------------------------------------


def _raw(fp: str) -> dict:
    return {
        "scanner": "sast",
        "rule_id": "py-eval",
        "severity": "high",
        "title": "eval",
        "file_path": f"{fp}.py",
        "line": 1,
        "snippet": "eval(x)",
        "remediation": "Do not.",
        "fingerprint": fp,
    }


@pytest.fixture
def env(db: Session, monkeypatch: pytest.MonkeyPatch) -> dict:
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
    state["repo"] = make_repo(db, make_user(db))
    return state


def _run(db: Session, env: dict, sha: str, branch: str, fps: list[str]) -> Scan:
    env["findings"] = [_raw(fp) for fp in fps]
    scan = queue_scan(db, env["repo"], sha, branch, "push")
    db.commit()
    make_session: Callable[[], Session] = lambda: db  # noqa: E731
    assert worker.run_once(make_session) is True
    db.expire_all()
    return db.get(Scan, scan.id)


def _states(db: Session, scan: Scan) -> dict[str, str]:
    rows = db.scalars(select(Finding).where(Finding.scan_id == scan.id))
    return {f.fingerprint: f.state for f in rows}


def test_two_branches_never_diff_against_each_other(db: Session, env: dict) -> None:
    _run(db, env, "1" * 40, "main", ["shared", "main-only"])
    first_feature = _run(db, env, "2" * 40, "feature", ["shared", "feature-only"])
    # A branch's first scan is compared with the default branch.
    assert _states(db, first_feature) == {
        "shared": "existing",
        "feature-only": "new",
        "main-only": "fixed",
    }
    # main changes; feature's next scan still compares with feature's own last scan.
    _run(db, env, "3" * 40, "main", ["shared"])
    second_feature = _run(db, env, "4" * 40, "feature", ["shared", "feature-only"])
    assert _states(db, second_feature) == {"shared": "existing", "feature-only": "existing"}
    # And main compares with main, not with the newer feature scan.
    main_again = _run(db, env, "5" * 40, "main", ["shared"])
    assert _states(db, main_again) == {"shared": "existing"}


def test_findings_are_kept_for_the_last_20_scans_per_branch(
    db: Session, env: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(scans, "KEEP_FINDINGS_FOR_SCANS", 3)
    main_scans = [_run(db, env, f"{i:040d}", "main", ["f"]) for i in range(5)]
    other = _run(db, env, "e" * 40, "other", ["g"])
    kept = [db.scalar(select(func.count()).where(Finding.scan_id == s.id)) for s in main_scans]
    assert kept == [0, 0, 1, 1, 1]
    assert db.scalar(select(func.count()).select_from(Scan)) == 6  # scan rows stay for trends
    # Another branch's findings are untouched ("g" new, plus "f" fixed against main).
    assert _states(db, other) == {"g": "new", "f": "fixed"}


# --- branch endpoints ----------------------------------------------------------------


@pytest.fixture
def world(db: Session, client: TestClient, monkeypatch: pytest.MonkeyPatch) -> dict:
    branches = [GitHubBranch("alpha", "1" * 40), GitHubBranch("main", MAIN_SHA)]
    heads = {b.name: b.sha for b in branches}

    def head(_token: str, _repo: str, branch: str) -> str:
        if branch not in heads:
            raise GitHubNotFoundError("get branch failed: 404")
        return heads[branch]

    monkeypatch.setattr(github, "list_branches", lambda *_: list(branches))
    monkeypatch.setattr(github, "branch_head", head)
    alice, bob = make_user(db, 1, "alice"), make_user(db, 2, "bob")
    repo = make_repo(db, alice)
    sign_in(client, alice)
    return {"repo": repo, "bob": bob, "branches": branches, "heads": heads}


def _done(db: Session, repo: Repository, branch: str, sha: str, high: int = 0) -> Scan:
    now = datetime.now(UTC) - timedelta(hours=1)
    scan = Scan(
        repository_id=repo.id,
        commit_sha=sha,
        branch=branch,
        trigger="push",
        status="done",
        score=100 - 10 * high,
        high=high,
        started_at=now,
        finished_at=now,
        created_at=now,
    )
    db.add(scan)
    db.commit()
    return scan


def test_list_branches_default_first_with_last_scan(
    client: TestClient, db: Session, world: dict
) -> None:
    repo = world["repo"]
    _done(db, repo, "main", "9" * 40)
    newest = _done(db, repo, "main", MAIN_SHA)
    body = client.get(f"/api/repos/{repo.id}/branches").json()
    assert [b["name"] for b in body] == ["main", "alpha"]
    assert body[0]["is_default"] is True and body[0]["head_sha"] == MAIN_SHA
    assert body[0]["last_scan"]["id"] == newest.id
    assert body[1]["last_scan"] is None


def test_patch_switch_and_ownership(client: TestClient, db: Session, world: dict) -> None:
    repo = world["repo"]
    response = client.patch(f"/api/repos/{repo.id}", json={"scan_all_branches": True})
    assert response.status_code == 200 and response.json()["scan_all_branches"] is True
    db.refresh(repo)
    assert repo.scan_all_branches is True

    sign_in(client, world["bob"])
    assert (
        client.patch(f"/api/repos/{repo.id}", json={"scan_all_branches": False}).status_code == 404
    )
    assert client.get(f"/api/repos/{repo.id}/branches").status_code == 404
    assert client.post(f"/api/repos/{repo.id}/scan-all").status_code == 404
    db.refresh(repo)
    assert repo.scan_all_branches is True


def test_manual_scan_of_a_branch_and_per_branch_cooldown(
    client: TestClient, db: Session, world: dict
) -> None:
    repo = world["repo"]
    main = client.post(f"/api/repos/{repo.id}/scan")
    assert main.status_code == 202 and main.json()["branch"] == "main"
    alpha = client.post(f"/api/repos/{repo.id}/scan", params={"branch": "alpha"})
    assert alpha.status_code == 202
    assert (alpha.json()["branch"], alpha.json()["commit_sha"]) == ("alpha", "1" * 40)
    # Still queued: the same scan comes back instead of a new one.
    assert client.post(f"/api/repos/{repo.id}/scan").json()["id"] == main.json()["id"]

    db.execute(Scan.__table__.update().values(status="done"))
    db.commit()
    assert client.post(f"/api/repos/{repo.id}/scan").status_code == 429
    missing = client.post(f"/api/repos/{repo.id}/scan", params={"branch": "nope"})
    assert missing.status_code == 404


def test_scan_all_reports_skipped_branches(
    client: TestClient, db: Session, world: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = world["repo"]
    many = [GitHubBranch(f"b{i:02d}", f"{i:040d}") for i in range(25)]
    many.append(GitHubBranch("main", MAIN_SHA))
    monkeypatch.setattr(github, "list_branches", lambda *_: list(many))
    _done(db, repo, "b00", f"{0:040d}")  # already scanned at its head
    db.add(
        Scan(
            repository_id=repo.id,
            commit_sha="c" * 40,
            branch="b01",
            trigger="manual",
            status="done",
            created_at=datetime.now(UTC),
        )
    )  # manual scan seconds ago, older commit: cooldown
    db.commit()

    body = client.post(f"/api/repos/{repo.id}/scan-all").json()
    queued = [s["branch"] for s in body["queued"]]
    skipped = {s["name"]: s["reason"] for s in body["skipped"]}
    assert queued[0] == "main"
    assert len(queued) == 18  # 20 considered, minus up_to_date and cooldown
    assert skipped["b00"] == "up_to_date" and skipped["b01"] == "cooldown"
    assert [n for n, r in skipped.items() if r == "limit"] == [f"b{i}" for i in range(19, 25)]


def test_branch_filters_on_findings_trends_and_scans(
    client: TestClient, db: Session, world: dict
) -> None:
    repo = world["repo"]
    main = _done(db, repo, "main", MAIN_SHA, high=1)
    alpha = _done(db, repo, "alpha", "1" * 40, high=2)
    for scan, fp in ((main, "m"), (alpha, "a")):
        db.add(
            Finding(
                scan_id=scan.id,
                repository_id=repo.id,
                scanner="sast",
                rule_id="r",
                severity="high",
                title="t",
                file_path="x.py",
                line=1,
                snippet="s",
                remediation="r",
                fingerprint=fp,
                state="new",
            )
        )
    db.commit()
    base = f"/api/repos/{repo.id}"
    assert [f["fingerprint"] for f in client.get(f"{base}/findings").json()] == ["m"]
    params = {"branch": "alpha"}
    assert [f["fingerprint"] for f in client.get(f"{base}/findings", params=params).json()] == ["a"]
    assert [t["scan_id"] for t in client.get(f"{base}/trends").json()] == [main.id]
    assert [t["scan_id"] for t in client.get(f"{base}/trends", params=params).json()] == [alpha.id]
    assert len(client.get(f"{base}/scans").json()) == 2
    assert [s["id"] for s in client.get(f"{base}/scans", params=params).json()] == [alpha.id]
    # The repo card and summary describe the default branch only.
    assert client.get(base).json()["score"] == 90
    assert client.get("/api/dashboard/summary").json()["score"] == 90


# --- rate-limit key behind a proxy ---------------------------------------------------------


def _request(peer: str, forwarded: str | None) -> Request:
    headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded else []
    return Request({"type": "http", "headers": headers, "client": (peer, 1234)})


def test_client_key_uses_the_proxys_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    assert client_key(_request("10.0.0.1", "6.6.6.6, 1.2.3.4")) == "10.0.0.1"  # hops=0
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    get_settings.cache_clear()
    # The caller can forge entries on the left, not the one our proxy appended.
    assert client_key(_request("10.0.0.1", "6.6.6.6, 1.2.3.4")) == "1.2.3.4"
    assert client_key(_request("10.0.0.1", None)) == "10.0.0.1"
