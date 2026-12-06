import hashlib
import hmac
import json

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Repository, Scan
from tests.api.helpers import HOOK_SECRET, make_repo, make_user

SHA = "b" * 40


def _send(
    client: TestClient,
    payload: dict,
    *,
    hook_id: str = "9",
    event: str = "push",
    delivery: str = "d-1",
    secret: str = HOOK_SECRET,
    signature: str | None = None,
):
    body = json.dumps(payload).encode()
    sig = signature or "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post(
        "/api/webhooks/github",
        content=body,
        headers={
            "X-GitHub-Hook-ID": hook_id,
            "X-GitHub-Event": event,
            "X-GitHub-Delivery": delivery,
            "X-Hub-Signature-256": sig,
            "Content-Type": "application/json",
        },
    )


def _push(ref: str = "refs/heads/main", after: str = SHA) -> dict:
    return {"ref": ref, "after": after, "deleted": False}


def _setup(db: Session) -> Repository:
    return make_repo(db, make_user(db), hook_id=9)


def test_push_to_default_branch_queues_scan(client: TestClient, db: Session) -> None:
    repo = _setup(db)
    response = _send(client, _push())
    assert response.status_code == 202
    assert response.json() == {"status": "queued"}
    scan = db.scalar(select(Scan))
    assert (scan.repository_id, scan.commit_sha, scan.trigger) == (repo.id, SHA, "push")


def test_bad_signature_is_rejected_before_anything(client: TestClient, db: Session) -> None:
    _setup(db)
    assert _send(client, _push(), secret="wrong-secret").status_code == 401
    assert _send(client, _push(), signature="sha256=00").status_code == 401
    assert db.scalar(select(Scan)) is None


def test_unknown_hook_id_looks_like_bad_signature(client: TestClient, db: Session) -> None:
    _setup(db)
    assert _send(client, _push(), hook_id="12345").status_code == 401
    assert _send(client, _push(), hook_id="not-a-number").status_code == 401


def test_repeated_delivery_is_ignored(client: TestClient, db: Session) -> None:
    _setup(db)
    assert _send(client, _push(), delivery="same").json()["status"] == "queued"
    assert _send(client, _push(after="c" * 40), delivery="same").json()["status"] == "duplicate"
    assert len(db.scalars(select(Scan)).all()) == 1


def test_same_commit_is_not_queued_twice(client: TestClient, db: Session) -> None:
    _setup(db)
    _send(client, _push(), delivery="one")
    _send(client, _push(), delivery="two")
    assert len(db.scalars(select(Scan)).all()) == 1


def test_other_branches_tags_and_deletes_are_ignored(client: TestClient, db: Session) -> None:
    _setup(db)
    assert (
        _send(client, _push(ref="refs/heads/feature"), delivery="1").json()["status"] == "ignored"
    )
    assert _send(client, _push(ref="refs/tags/v1"), delivery="2").json()["status"] == "ignored"
    assert _send(client, _push(after="0" * 40), delivery="3").json()["status"] == "ignored"
    assert db.scalar(select(Scan)) is None


def test_ping(client: TestClient, db: Session) -> None:
    _setup(db)
    assert _send(client, {"zen": "hi"}, event="ping").json() == {"status": "pong"}


def test_inactive_repo_is_rejected(client: TestClient, db: Session) -> None:
    repo = _setup(db)
    repo.active = False
    db.commit()
    assert _send(client, _push()).status_code == 401


def test_webhook_rate_limit(client: TestClient, db: Session, monkeypatch) -> None:
    from app.services.ratelimit import webhook_limiter

    monkeypatch.setattr(webhook_limiter, "limit", 3)
    _setup(db)
    codes = [
        _send(client, {"zen": "x"}, event="ping", delivery=f"d{i}").status_code for i in range(4)
    ]
    assert codes == [202, 202, 202, 429]
