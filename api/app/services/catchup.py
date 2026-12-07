"""Catch-up check for missed webhooks. Owner: Dev A.

A free host can be asleep when GitHub sends a push (GitHub waits only 10 s). When the
dashboard lists repos, compare each repo's HEAD with the last scanned commit and queue a
scan if they differ. Checked at most once per repo every few minutes.
"""

import logging
import time

import httpx
from sqlalchemy.orm import Session

from app.models import Repository, User
from app.security import decrypt
from app.services import github
from app.services.scans import latest_scan, queue_scan

log = logging.getLogger(__name__)

CHECK_EVERY_SECONDS = 300
_last_checked: dict[int, float] = {}


def catch_up(db: Session, user: User, repos: list[Repository]) -> None:
    now = time.monotonic()
    due = [r for r in repos if now - _last_checked.get(r.id, -1e9) >= CHECK_EVERY_SECONDS]
    if not due:
        return
    try:
        token = decrypt(user.access_token)
    except RuntimeError:
        return
    queued = False
    for repo in due:
        _last_checked[repo.id] = now
        try:
            head = github.branch_head(token, repo.full_name, repo.default_branch)
        except (github.GitHubError, httpx.HTTPError, OSError) as exc:
            log.info("catch-up skipped for repo %s: %s", repo.id, type(exc).__name__)
            continue
        last = latest_scan(db, repo.id, repo.default_branch)
        if last is None or last.commit_sha != head:
            queue_scan(db, repo, head, repo.default_branch, "push")
            queued = True
    if queued:
        db.commit()
