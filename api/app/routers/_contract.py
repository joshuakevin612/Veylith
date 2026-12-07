"""Shared bits for routers. Owner: Dev A."""

import logging
from collections.abc import Callable
from typing import Any

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Repository, User
from app.security import PersonalToken
from app.services import github

UNAUTHORIZED: dict[int | str, dict[str, Any]] = {401: {"description": "Not signed in"}}
NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"description": "Not found for this user"}}

log = logging.getLogger(__name__)


def not_implemented() -> HTTPException:
    """Placeholder so the contract can ship before the endpoint does."""
    return HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "Not implemented yet")


def owned_repo(db: Session, user: User, repo_id: int) -> Repository:
    """The user's repository, or 404. Never reveals whether another user's repo exists."""
    repo = db.scalar(
        select(Repository).where(Repository.id == repo_id, Repository.user_id == user.id)
    )
    if repo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Repository not found")
    return repo


def call_github[T](fn: Callable[..., T], *args: Any) -> T:
    """Run a GitHub call, turning its errors into clean HTTP errors."""
    personal = bool(args) and isinstance(args[0], PersonalToken)
    try:
        return fn(*args)
    except github.GitHubAuthError as exc:
        if personal:
            # Signing in again would not help: the user's own token is the problem.
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "GitHub rejected your personal token. Replace or remove it in Settings.",
            ) from exc
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "GitHub access expired, sign in again"
        ) from exc
    except github.GitHubForbiddenError as exc:
        if personal:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Your personal token lacks a permission Veylith needs. See Settings.",
            ) from exc
        log.warning("GitHub call %s failed: %s", fn.__name__, type(exc).__name__)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "GitHub request failed") from exc
    except (github.GitHubError, httpx.HTTPError, OSError) as exc:
        log.warning("GitHub call %s failed: %s", fn.__name__, type(exc).__name__)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "GitHub request failed") from exc
