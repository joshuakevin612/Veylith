"""GitHub OAuth sign-in and the current user. Owner: Dev A."""

import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import User
from app.routers._contract import UNAUTHORIZED
from app.schemas import GithubTokenIn, Me
from app.security import (
    SESSION_COOKIE,
    SESSION_DAYS,
    STATE_COOKIE,
    cookie_is_secure,
    create_session,
    current_user,
    encrypt,
    new_state,
    session_user,
    states_match,
)
from app.services import github
from app.services.account import delete_user

router = APIRouter(tags=["auth"])
log = logging.getLogger(__name__)

STATE_MAX_AGE = 600


def _callback_url() -> str:
    # The browser reaches the API through the Next.js rewrite, so the cookie stays first-party.
    return f"{get_settings().web_url}/api/auth/github/callback"


@router.get("/auth/github/login", status_code=307, response_class=RedirectResponse)
def github_login() -> RedirectResponse:
    """Redirect to GitHub's consent screen."""
    state = new_state()
    url = github.authorize_url(get_settings().github_client_id, _callback_url(), state)
    response = RedirectResponse(url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
    response.set_cookie(
        STATE_COOKIE,
        state,
        max_age=STATE_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=cookie_is_secure(),
        path="/api/auth/github",
    )
    return response


def _fail(reason: str) -> RedirectResponse:
    log.warning("GitHub sign-in failed: %s", reason)
    response = RedirectResponse(
        f"{get_settings().web_url}/login?error=signin",
        status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    )
    response.delete_cookie(STATE_COOKIE, path="/api/auth/github")
    return response


@router.get("/auth/github/callback", status_code=307, response_class=RedirectResponse)
def github_callback(
    code: str, state: str, request: Request, db: Session = Depends(get_db)
) -> RedirectResponse:
    """Finish OAuth, set the session cookie, redirect to /dashboard."""
    if not states_match(request.cookies.get(STATE_COOKIE), state):
        return _fail("state mismatch")
    settings = get_settings()
    try:
        token = github.exchange_code(
            settings.github_client_id, settings.github_client_secret, code, _callback_url()
        )
        profile = github.get_user(token)
    except (github.GitHubError, httpx.HTTPError) as exc:
        return _fail(type(exc).__name__ if isinstance(exc, httpx.HTTPError) else str(exc))

    user = db.scalar(select(User).where(User.github_id == profile.id))
    if user is None:
        user = User(github_id=profile.id, login=profile.login, access_token="")
        db.add(user)
    user.login = profile.login
    user.avatar_url = profile.avatar_url
    user.access_token = encrypt(token)
    db.commit()

    response = RedirectResponse(
        f"{settings.web_url}/dashboard", status_code=status.HTTP_307_TEMPORARY_REDIRECT
    )
    response.delete_cookie(STATE_COOKIE, path="/api/auth/github")
    response.set_cookie(
        SESSION_COOKIE,
        create_session(user.id, user.session_version),
        max_age=SESSION_DAYS * 24 * 3600,
        httponly=True,
        samesite="lax",
        secure=cookie_is_secure(),
        path="/",
    )
    return response


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> None:
    """Sign out everywhere: ends every session of the user and clears the cookie."""
    user = session_user(request, db)
    if user is not None:
        user.session_version += 1
        db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me", response_model=Me, responses=UNAUTHORIZED)
def me(user: User = Depends(current_user)) -> Me:
    return _me(user)


def _me(user: User) -> Me:
    return Me(
        id=user.id,
        login=user.login,
        avatar_url=user.avatar_url,
        has_personal_token=user.personal_token is not None,
    )


BAD_TOKEN = {400: {"description": "GitHub rejected the token, or it belongs to another user"}}


@router.put("/me/github-token", response_model=Me, responses={**UNAUTHORIZED, **BAD_TOKEN})
def set_github_token(
    body: GithubTokenIn, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Me:
    """Use your own personal access token for GitHub calls instead of the sign-in token.

    Checked with GitHub: it must belong to the signed-in user. Stored encrypted; never
    returned or logged. A token GitHub later rejects is an error, with no fallback.
    """
    token = body.token.get_secret_value().strip()
    try:
        owner = github.get_user(token)
    except github.GitHubError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "GitHub rejected this token") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "GitHub request failed") from exc
    if owner.id != user.github_id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "This token belongs to another GitHub account"
        )
    user.personal_token = encrypt(token)
    db.commit()
    return _me(user)


@router.delete("/me/github-token", response_model=Me, responses=UNAUTHORIZED)
def remove_github_token(user: User = Depends(current_user), db: Session = Depends(get_db)) -> Me:
    """Go back to the sign-in token for GitHub calls."""
    user.personal_token = None
    db.commit()
    return _me(user)


@router.delete("/me", status_code=204, responses=UNAUTHORIZED)
def delete_account(
    response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> None:
    """Delete the account: remove every webhook, revoke Veylith's GitHub authorisation
    where possible, then delete the user and all repositories, scans and findings.
    Clears the session cookie."""
    delete_user(db, user)
    response.delete_cookie(SESSION_COOKIE, path="/")
