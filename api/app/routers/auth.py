"""GitHub OAuth sign-in and the current user. Owner: Dev A.

Endpoints are declared here so the contract (openapi.json) is complete; the OAuth flow
itself lands in a later PR.
"""

from fastapi import APIRouter
from fastapi.responses import RedirectResponse

from app.routers._contract import UNAUTHORIZED, not_implemented
from app.schemas import Me

router = APIRouter(tags=["auth"])


@router.get("/auth/github/login", status_code=307, response_class=RedirectResponse)
def github_login() -> RedirectResponse:
    """Redirect to GitHub's consent screen."""
    raise not_implemented()


@router.get("/auth/github/callback", status_code=307, response_class=RedirectResponse)
def github_callback(code: str, state: str) -> RedirectResponse:
    """Finish OAuth, set the session cookie, redirect to /dashboard."""
    raise not_implemented()


@router.post("/auth/logout", status_code=204)
def logout() -> None:
    """Clear the session cookie."""
    raise not_implemented()


@router.get("/me", response_model=Me, responses=UNAUTHORIZED)
def me() -> Me:
    raise not_implemented()
