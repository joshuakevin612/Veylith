"""Repositories on GitHub that the user can connect. Owner: Dev A."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Repository, User
from app.routers._contract import UNAUTHORIZED, call_github
from app.schemas import GithubRepo
from app.security import current_user, decrypt
from app.services import github

router = APIRouter(tags=["github"])


@router.get("/github/repos", response_model=list[GithubRepo], responses=UNAUTHORIZED)
def list_github_repos(
    user: User = Depends(current_user), db: Session = Depends(get_db)
) -> list[GithubRepo]:
    """Repos the user has admin rights on (needed to install a webhook)."""
    repos = call_github(github.list_admin_repos, decrypt(user.access_token))
    connected = set(
        db.scalars(
            select(Repository.github_repo_id).where(
                Repository.user_id == user.id, Repository.active.is_(True)
            )
        )
    )
    return [
        GithubRepo(
            github_repo_id=r.id,
            full_name=r.full_name,
            default_branch=r.default_branch,
            private=r.private,
            connected=r.id in connected,
        )
        for r in repos
    ]
