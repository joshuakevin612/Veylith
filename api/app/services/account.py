"""Deleting an account. Owner: Dev A."""

import logging

import httpx
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Finding, FindingTriage, Repository, Scan, User
from app.security import decrypt, github_token
from app.services import github

log = logging.getLogger(__name__)

GITHUB_FAILURES = (github.GitHubError, httpx.HTTPError, OSError, RuntimeError)


def delete_user(db: Session, user: User) -> None:
    """Remove webhooks and revoke the GitHub authorisation where possible, then delete
    the user and every row under it. GitHub failures never stop the deletion."""
    repos = list(db.scalars(select(Repository).where(Repository.user_id == user.id)))
    try:
        hook_token: str | None = github_token(user)
    except RuntimeError:
        hook_token = None
    try:
        oauth_token: str | None = decrypt(user.access_token)
    except RuntimeError:
        oauth_token = None

    if hook_token:
        for repo in repos:
            if repo.webhook_id is None:
                continue
            try:
                github.delete_hook(hook_token, repo.full_name, repo.webhook_id)
            except GITHUB_FAILURES as exc:
                log.warning(
                    "account deletion: hook of repo %s left: %s", repo.id, type(exc).__name__
                )
    if oauth_token:
        # The grant belongs to the sign-in token, never the user's own token.
        settings = get_settings()
        try:
            github.revoke_grant(
                settings.github_client_id, settings.github_client_secret, oauth_token
            )
        except GITHUB_FAILURES as exc:
            log.warning("account deletion: grant not revoked: %s", type(exc).__name__)

    # Explicit deletes, child rows first: does not rely on ON DELETE CASCADE being enforced.
    repo_ids = [r.id for r in repos]
    if repo_ids:
        db.execute(delete(Finding).where(Finding.repository_id.in_(repo_ids)))
        db.execute(delete(FindingTriage).where(FindingTriage.repository_id.in_(repo_ids)))
        db.execute(delete(Scan).where(Scan.repository_id.in_(repo_ids)))
        db.execute(delete(Repository).where(Repository.id.in_(repo_ids)))
    db.execute(delete(User).where(User.id == user.id))
    db.commit()
