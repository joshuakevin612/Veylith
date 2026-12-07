"""Cleanup and safety (H3): logout everywhere, account deletion, disconnect, deliveries."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import worker
from app.models import Finding, FindingTriage, Repository, Scan, User, WebhookDelivery
from app.security import SESSION_COOKIE, create_session
from app.services import github
from tests.api.helpers import FAKE_TOKEN, make_repo, make_user, sign_in

# --- logout ends every session ---------------------------------------------------------


def test_logout_ends_every_session(client: TestClient, db: Session) -> None:
    user = make_user(db)
    other_device = create_session(user.id, user.session_version)
    sign_in(client, user)
    assert client.get("/api/me").status_code == 200

    assert client.post("/api/auth/logout").status_code == 204
    client.cookies.set(SESSION_COOKIE, other_device)
    assert client.get("/api/me").status_code == 401
    db.refresh(user)
    assert user.session_version == 1

    sign_in(client, user)  # a new sign-in works again
    assert client.get("/api/me").status_code == 200


def test_logout_without_a_session_just_clears_the_cookie(client: TestClient) -> None:
    assert client.post("/api/auth/logout").status_code == 204


def test_session_without_version_is_rejected(client: TestClient, db: Session) -> None:
    """Tokens from before this change carry no version: everyone signs in again once."""
    user = make_user(db)
    now = datetime.now(UTC)
    old = jwt.encode(
        {"sub": str(user.id), "iat": now, "exp": now + timedelta(days=1)}, "s" * 48, "HS256"
    )
    client.cookies.set(SESSION_COOKIE, old)
    assert client.get("/api/me").status_code == 401


# --- disconnect when GitHub refuses -----------------------------------------------------


def test_disconnect_still_deactivates_when_github_refuses(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_args: object) -> None:
        raise github.GitHubError("delete hook failed: 403")

    monkeypatch.setattr(github, "delete_hook", refuse)
    user = make_user(db)
    repo = make_repo(db, user)
    sign_in(client, user)
    r = client.delete(f"/api/repos/{repo.id}")
    assert r.status_code == 200
    body = r.json()
    assert body["webhook_removed"] is False
    assert "by hand" in body["message"]
    db.refresh(repo)
    assert not repo.active and repo.webhook_id is None


# --- webhook delivery cleanup -----------------------------------------------------------


def test_old_webhook_deliveries_are_pruned(db: Session) -> None:
    now = datetime.now(UTC)
    db.add_all(
        [
            WebhookDelivery(delivery_id="old", received_at=now - timedelta(days=8)),
            WebhookDelivery(delivery_id="new", received_at=now - timedelta(days=1)),
        ]
    )
    db.commit()
    make_session: Callable[[], Session] = lambda: db  # noqa: E731
    assert worker.prune_deliveries(make_session) == 1
    assert list(db.scalars(select(WebhookDelivery.delivery_id))) == ["new"]


# --- account deletion -------------------------------------------------------------------


def _fill(db: Session, repo: Repository) -> None:
    scan = Scan(repository_id=repo.id, commit_sha="a" * 40, branch="main", trigger="push")
    db.add(scan)
    db.flush()
    db.add(
        Finding(
            scan_id=scan.id,
            repository_id=repo.id,
            scanner="sast",
            rule_id="r",
            severity="low",
            title="t",
            file_path="f.py",
            line=1,
            snippet="x",
            remediation="y",
            fingerprint="fp",
            state="new",
        )
    )
    db.add(FindingTriage(repository_id=repo.id, fingerprint="fp", status="ignored"))
    db.commit()


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> dict:
    calls: dict = {"hooks": [], "revoked": []}
    monkeypatch.setattr(github, "delete_hook", lambda *a: calls["hooks"].append(a))
    monkeypatch.setattr(github, "revoke_grant", lambda *a: calls["revoked"].append(a))
    return calls


def test_delete_account_removes_everything(client: TestClient, db: Session, calls: dict) -> None:
    alice, bob = make_user(db, 1, "alice"), make_user(db, 2, "bob")
    a1 = make_repo(db, alice, 100, "alice/one", hook_id=1)
    a2 = make_repo(db, alice, 101, "alice/two", hook_id=2)
    b1 = make_repo(db, bob, 100, "alice/one", hook_id=3)  # same GitHub repo, Bob's own hook
    for repo in (a1, a2, b1):
        _fill(db, repo)
    sign_in(client, alice)

    r = client.delete("/api/me")
    assert r.status_code == 204
    assert SESSION_COOKIE in r.headers.get("set-cookie", "")
    assert sorted(h[2] for h in calls["hooks"]) == [1, 2]
    assert all(h[0] == FAKE_TOKEN for h in calls["hooks"])
    ((client_id, _secret, token),) = calls["revoked"]
    assert (client_id, token) == ("test-client", FAKE_TOKEN)

    db.expire_all()
    assert db.scalar(select(User.login)) == "bob"
    assert list(db.scalars(select(Repository.full_name))) == ["alice/one"]  # Bob's
    for model in (Scan, Finding, FindingTriage):
        assert db.scalar(select(func.count()).select_from(model)) == 1  # Bob's only
    assert client.get("/api/me").status_code == 401


def test_delete_account_survives_github_failures(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_args: object) -> None:
        raise github.GitHubError("nope")

    monkeypatch.setattr(github, "delete_hook", fail)
    monkeypatch.setattr(github, "revoke_grant", fail)
    user = make_user(db)
    _fill(db, make_repo(db, user))
    sign_in(client, user)
    assert client.delete("/api/me").status_code == 204
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(User)) == 0
    assert db.scalar(select(func.count()).select_from(Finding)) == 0


def test_delete_account_needs_sign_in(client: TestClient) -> None:
    assert client.delete("/api/me").status_code == 401


def test_revoke_grant_calls_github(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict = {}

    def fake(method: str, url: str, **kwargs: object):
        seen.update(method=method, url=url, **kwargs)
        return type("R", (), {"status_code": 204})()

    monkeypatch.setattr(github.httpx, "request", fake)
    github.revoke_grant("cid", "csecret", FAKE_TOKEN)
    assert seen["method"] == "DELETE"
    assert seen["url"] == "https://api.github.com/applications/cid/grant"
    assert seen["auth"] == ("cid", "csecret")
    assert seen["json"] == {"access_token": FAKE_TOKEN}
