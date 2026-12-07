"""Shared builders for API tests."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Repository, User
from app.security import SESSION_COOKIE, create_session, encrypt

FAKE_TOKEN = "gho_" + "t" * 36
HOOK_SECRET = "hook-secret-" + "z" * 20


def make_user(db: Session, github_id: int = 1, login: str = "octo") -> User:
    user = User(github_id=github_id, login=login, access_token=encrypt(FAKE_TOKEN))
    db.add(user)
    db.commit()
    return user


def sign_in(client: TestClient, user: User) -> None:
    client.cookies.set(SESSION_COOKIE, create_session(user.id, user.session_version or 0))


def make_repo(
    db: Session,
    user: User,
    github_repo_id: int = 100,
    full_name: str = "octo/app",
    hook_id: int = 9,
) -> Repository:
    repo = Repository(
        user_id=user.id,
        github_repo_id=github_repo_id,
        full_name=full_name,
        default_branch="main",
        webhook_id=hook_id,
        webhook_secret=encrypt(HOOK_SECRET),
        active=True,
    )
    db.add(repo)
    db.commit()
    return repo
