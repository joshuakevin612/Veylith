"""GitHub webhook receiver. Owner: Dev A.

Order matters: find the repo by the hook id header, verify the HMAC signature over the raw
body, and only then parse JSON or touch anything else.
"""

import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Repository, WebhookDelivery
from app.security import decrypt, verify_github_signature
from app.services.ratelimit import client_key, webhook_limiter
from app.services.scans import queue_scan

router = APIRouter(tags=["webhooks"])
log = logging.getLogger(__name__)

MAX_BODY = 5 * 2**20
ZERO_SHA = "0" * 40
BRANCH_PREFIX = "refs/heads/"


class WebhookAck(BaseModel):
    status: str


def _reject() -> HTTPException:
    # One answer for "unknown hook" and "bad signature", so callers learn nothing.
    return HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid signature")


@router.post(
    "/webhooks/github",
    response_model=WebhookAck,
    status_code=202,
    responses={
        401: {"description": "Bad or missing signature"},
        429: {"description": "Too many deliveries"},
    },
)
async def github_webhook(request: Request, db: Session = Depends(get_db)) -> WebhookAck:
    if not webhook_limiter.allow(client_key(request)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests")
    hook_id = request.headers.get("x-github-hook-id", "")
    signature = request.headers.get("x-hub-signature-256")
    if not hook_id.isdigit():
        raise _reject()
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Payload too large")

    repo = db.scalar(
        select(Repository).where(Repository.webhook_id == int(hook_id), Repository.active.is_(True))
    )
    if repo is None or not verify_github_signature(decrypt(repo.webhook_secret), body, signature):
        raise _reject()

    delivery = request.headers.get("x-github-delivery", "")[:64]
    if delivery:
        try:
            db.add(WebhookDelivery(delivery_id=delivery))
            db.flush()
        except IntegrityError:
            db.rollback()
            return WebhookAck(status="duplicate")

    event = request.headers.get("x-github-event", "")
    if event == "ping":
        db.commit()
        return WebhookAck(status="pong")
    if event != "push":
        db.commit()
        return WebhookAck(status="ignored")

    try:
        payload = json.loads(body)
        ref, after = payload["ref"], payload["after"]
    except (ValueError, KeyError, TypeError):
        db.commit()
        return WebhookAck(status="ignored")

    # Branch pushes only: tags (refs/tags/...) and branch deletions are never scanned.
    branch = ref[len(BRANCH_PREFIX) :] if isinstance(ref, str) else ""
    if (
        not isinstance(ref, str)
        or not ref.startswith(BRANCH_PREFIX)
        or not branch
        or len(branch) > 255
        or not isinstance(after, str)
        or len(after) != 40
        or payload.get("deleted")
        or after == ZERO_SHA
        or (branch != repo.default_branch and not repo.scan_all_branches)
    ):
        db.commit()
        return WebhookAck(status="ignored")

    queue_scan(db, repo, after, branch, "push")
    db.commit()
    return WebhookAck(status="queued")
