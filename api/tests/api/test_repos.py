import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Repository, Scan
from app.security import decrypt
from app.services import github
from tests.api.helpers import FAKE_TOKEN, make_repo, make_user, sign_in

SHA = "a" * 40


@pytest.fixture
def fake_github(monkeypatch: pytest.MonkeyPatch) -> dict:
    calls: dict = {"hooks": [], "deleted": []}

    def get_repo(token: str, repo_id: int) -> github.GitHubRepo:
        assert token == FAKE_TOKEN
        return github.GitHubRepo(repo_id, "octo/app", "main", private=True, admin=repo_id != 666)

    def create_hook(token: str, full_name: str, url: str, secret: str) -> int:
        calls["hooks"].append((full_name, url, secret))
        return 555

    monkeypatch.setattr(github, "get_repo", get_repo)
    monkeypatch.setattr(github, "create_push_hook", create_hook)
    monkeypatch.setattr(github, "branch_head", lambda *_: SHA)
    monkeypatch.setattr(github, "delete_hook", lambda *a: calls["deleted"].append(a))
    monkeypatch.setattr(
        github,
        "list_admin_repos",
        lambda _t: [
            github.GitHubRepo(100, "octo/app", "main", False, True),
            github.GitHubRepo(101, "octo/other", "dev", True, True),
        ],
    )
    monkeypatch.setenv("WEBHOOK_URL", "https://hooks.example.test/api/webhooks/github")
    from app.config import get_settings

    get_settings.cache_clear()
    return calls


def test_everything_needs_sign_in(client: TestClient) -> None:
    for method, path in [
        ("get", "/api/repos"),
        ("post", "/api/repos"),
        ("get", "/api/repos/1"),
        ("delete", "/api/repos/1"),
        ("get", "/api/github/repos"),
    ]:
        assert client.request(method, path).status_code == 401, path


def test_connect_installs_hook_and_queues_initial_scan(
    client: TestClient, db: Session, fake_github: dict
) -> None:
    user = make_user(db)
    sign_in(client, user)
    response = client.post("/api/repos", json={"github_repo_id": 100})
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["full_name"] == "octo/app"
    assert body["last_scan"]["status"] == "queued"
    assert body["last_scan"]["trigger"] == "initial"
    assert body["score"] is None

    (full_name, url, secret) = fake_github["hooks"][0]
    assert url == "https://hooks.example.test/api/webhooks/github"
    repo = db.scalar(select(Repository))
    assert repo.webhook_id == 555
    assert repo.webhook_secret != secret
    assert decrypt(repo.webhook_secret) == secret


def test_connect_twice_is_idempotent(client: TestClient, db: Session, fake_github: dict) -> None:
    sign_in(client, make_user(db))
    client.post("/api/repos", json={"github_repo_id": 100})
    client.post("/api/repos", json={"github_repo_id": 100})
    assert len(fake_github["hooks"]) == 1
    assert len(db.scalars(select(Scan)).all()) == 1


def test_connect_requires_admin(client: TestClient, db: Session, fake_github: dict) -> None:
    sign_in(client, make_user(db))
    assert client.post("/api/repos", json={"github_repo_id": 666}).status_code == 403


def test_github_repo_list_marks_connected(
    client: TestClient, db: Session, fake_github: dict
) -> None:
    user = make_user(db)
    make_repo(db, user, github_repo_id=100)
    sign_in(client, user)
    repos = client.get("/api/github/repos").json()
    assert [(r["full_name"], r["connected"]) for r in repos] == [
        ("octo/app", True),
        ("octo/other", False),
    ]


def test_users_cannot_see_each_others_repos(client: TestClient, db: Session) -> None:
    alice, bob = make_user(db, 1, "alice"), make_user(db, 2, "bob")
    repo = make_repo(db, alice)
    sign_in(client, bob)
    assert client.get("/api/repos").json() == []
    assert client.get(f"/api/repos/{repo.id}").status_code == 404
    assert client.delete(f"/api/repos/{repo.id}").status_code == 404
    sign_in(client, alice)
    assert client.get(f"/api/repos/{repo.id}").status_code == 200


def test_disconnect_removes_hook(client: TestClient, db: Session, fake_github: dict) -> None:
    user = make_user(db)
    repo = make_repo(db, user, hook_id=9)
    sign_in(client, user)
    r = client.delete(f"/api/repos/{repo.id}")
    assert r.status_code == 200
    assert r.json() == {"webhook_removed": True, "message": None}
    assert fake_github["deleted"] == [(FAKE_TOKEN, "octo/app", 9)]
    assert client.get("/api/repos").json() == []
    db.refresh(repo)
    assert not repo.active and repo.webhook_id is None


def test_github_auth_error_becomes_401(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    def expired(_token: str) -> list:
        raise github.GitHubAuthError("token rejected")

    monkeypatch.setattr(github, "list_admin_repos", expired)
    sign_in(client, make_user(db))
    assert client.get("/api/github/repos").status_code == 401
