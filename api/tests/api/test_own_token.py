"""Own token (H5): add, check, use without fallback, remove. Never returned or logged."""

import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import worker
from app.models import Scan
from app.security import PersonalToken, decrypt, github_token
from app.services import github
from app.services.scans import queue_scan
from tests.api.helpers import FAKE_TOKEN, make_repo, make_user, sign_in

PAT = "github_pat_" + "p" * 40
OTHER_PAT = "github_pat_" + "o" * 40
BAD_PAT = "github_pat_" + "b" * 40


@pytest.fixture
def gh(monkeypatch: pytest.MonkeyPatch) -> dict:
    seen: dict = {"tokens": []}

    def get_user(token: str) -> github.GitHubUser:
        if token == PAT:
            return github.GitHubUser(1, "octo", None)
        if token == OTHER_PAT:
            return github.GitHubUser(2, "someone-else", None)
        raise github.GitHubAuthError("user: token rejected")

    def list_admin_repos(token: str) -> list:
        seen["tokens"].append(token)
        if token == BAD_PAT:
            raise github.GitHubAuthError("list repos: token rejected")
        return []

    monkeypatch.setattr(github, "get_user", get_user)
    monkeypatch.setattr(github, "list_admin_repos", list_admin_repos)
    return seen


@pytest.fixture
def user(client: TestClient, db: Session):
    user = make_user(db, 1, "octo")
    sign_in(client, user)
    return user


def test_add_use_and_remove_token(
    client: TestClient, db: Session, gh: dict, user, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    r = client.put("/api/me/github-token", json={"token": PAT})
    assert r.status_code == 200
    assert r.json()["has_personal_token"] is True
    assert PAT not in r.text
    db.refresh(user)
    assert user.personal_token != PAT and decrypt(user.personal_token) == PAT
    assert client.get("/api/me").json()["has_personal_token"] is True

    assert client.get("/api/github/repos").status_code == 200
    assert gh["tokens"] == [PAT]

    r = client.delete("/api/me/github-token")
    assert r.status_code == 200 and r.json()["has_personal_token"] is False
    client.get("/api/github/repos")
    assert gh["tokens"] == [PAT, FAKE_TOKEN]
    assert PAT not in caplog.text


def test_token_of_another_account_is_refused(client: TestClient, db: Session, gh: dict, user):
    r = client.put("/api/me/github-token", json={"token": OTHER_PAT})
    assert r.status_code == 400
    assert OTHER_PAT not in r.text
    db.refresh(user)
    assert user.personal_token is None


def test_rejected_token_is_refused(client: TestClient, db: Session, gh: dict, user) -> None:
    assert client.put("/api/me/github-token", json={"token": BAD_PAT}).status_code == 400
    assert client.put("/api/me/github-token", json={"token": ""}).status_code == 422
    db.refresh(user)
    assert user.personal_token is None


def test_rejected_personal_token_is_an_error_without_fallback(
    client: TestClient, db: Session, gh: dict, user
) -> None:
    from app.security import encrypt

    user.personal_token = encrypt(BAD_PAT)
    db.commit()
    r = client.get("/api/github/repos")
    assert r.status_code == 403  # not 401: signing in again would not help
    assert "personal token" in r.json()["detail"]
    assert gh["tokens"] == [BAD_PAT]  # the sign-in token was not tried


def test_token_helper_marks_personal_tokens(db: Session) -> None:
    from app.security import encrypt

    user = make_user(db)
    assert not isinstance(github_token(user), PersonalToken)
    user.personal_token = encrypt(PAT)
    token = github_token(user)
    assert isinstance(token, PersonalToken) and token == PAT
    assert PAT not in repr(token)


def test_worker_reports_a_rejected_personal_token(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.security import encrypt

    def download(token: str, *_args: object) -> None:
        assert token == BAD_PAT
        raise github.GitHubAuthError("download tarball: token rejected")

    monkeypatch.setattr(github, "download_tarball", download)
    user = make_user(db)
    user.personal_token = encrypt(BAD_PAT)
    db.commit()
    scan = queue_scan(db, make_repo(db, user), "a" * 40, "main", "push")
    db.commit()
    worker.run_once(lambda: db)
    db.expire_all()
    scan = db.get(Scan, scan.id)
    assert scan.status == "failed"
    assert "personal token" in scan.error


def test_token_routes_need_sign_in(client: TestClient) -> None:
    assert client.put("/api/me/github-token", json={"token": PAT}).status_code == 401
    assert client.delete("/api/me/github-token").status_code == 401
