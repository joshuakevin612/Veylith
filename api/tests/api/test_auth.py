from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.security import SESSION_COOKIE, STATE_COOKIE, create_session, decrypt
from app.services import github

FAKE_TOKEN = "gho_" + "t" * 36


@pytest.fixture
def fake_github(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(github, "exchange_code", lambda *_args: FAKE_TOKEN)
    monkeypatch.setattr(
        github,
        "get_user",
        lambda token: github.GitHubUser(id=42, login="octo", avatar_url="https://a/42"),
    )


def _login(client: TestClient) -> str:
    response = client.get("/api/auth/github/login")
    assert response.status_code == 307
    query = parse_qs(urlparse(response.headers["location"]).query)
    assert query["scope"] == ["read:user repo admin:repo_hook"]
    assert query["redirect_uri"] == ["http://localhost:3000/api/auth/github/callback"]
    return query["state"][0]


def test_login_sets_state_cookie(client: TestClient) -> None:
    state = _login(client)
    assert client.cookies.get(STATE_COOKIE) == state


def test_callback_creates_user_and_session(
    client: TestClient, db: Session, fake_github: None
) -> None:
    state = _login(client)
    response = client.get(f"/api/auth/github/callback?code=abc&state={state}")
    assert response.status_code == 307
    assert response.headers["location"] == "http://localhost:3000/dashboard"
    assert "httponly" in response.headers["set-cookie"].lower()

    user = db.scalar(select(User).where(User.github_id == 42))
    assert user is not None
    assert user.access_token != FAKE_TOKEN
    assert decrypt(user.access_token) == FAKE_TOKEN

    me = client.get("/api/me")
    assert me.status_code == 200
    assert me.json() == {
        "id": user.id,
        "login": "octo",
        "avatar_url": "https://a/42",
        "has_personal_token": False,
    }


def test_callback_rejects_wrong_state(client: TestClient, db: Session, fake_github: None) -> None:
    _login(client)
    response = client.get("/api/auth/github/callback?code=abc&state=forged")
    assert response.headers["location"].endswith("/login?error=signin")
    assert db.scalar(select(User)) is None
    assert client.get("/api/me").status_code == 401


def test_callback_rejects_missing_state_cookie(client: TestClient, fake_github: None) -> None:
    response = client.get("/api/auth/github/callback?code=abc&state=anything")
    assert response.headers["location"].endswith("/login?error=signin")


def test_second_sign_in_updates_same_user(
    client: TestClient, db: Session, fake_github: None
) -> None:
    for _ in range(2):
        state = _login(client)
        client.get(f"/api/auth/github/callback?code=abc&state={state}")
    assert len(db.scalars(select(User)).all()) == 1


def test_me_requires_session(client: TestClient) -> None:
    assert client.get("/api/me").status_code == 401
    client.cookies.set(SESSION_COOKIE, "not-a-jwt")
    assert client.get("/api/me").status_code == 401


def test_session_for_deleted_user_is_rejected(client: TestClient) -> None:
    client.cookies.set(SESSION_COOKIE, create_session(999, 0))
    assert client.get("/api/me").status_code == 401


def test_logout_clears_cookie(client: TestClient, fake_github: None) -> None:
    state = _login(client)
    client.get(f"/api/auth/github/callback?code=abc&state={state}")
    response = client.post("/api/auth/logout")
    assert response.status_code == 204
    assert client.get("/api/me").status_code == 401
