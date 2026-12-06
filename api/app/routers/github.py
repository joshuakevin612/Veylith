"""Repositories on GitHub that the user can connect. Owner: Dev A."""

from fastapi import APIRouter

from app.routers._contract import UNAUTHORIZED, not_implemented
from app.schemas import GithubRepo

router = APIRouter(tags=["github"])


@router.get("/github/repos", response_model=list[GithubRepo], responses=UNAUTHORIZED)
def list_github_repos() -> list[GithubRepo]:
    """Repos the user has admin rights on (needed to install a webhook)."""
    raise not_implemented()
