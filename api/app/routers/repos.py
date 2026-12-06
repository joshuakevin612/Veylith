"""Monitored repositories: connect, list, disconnect. Owner: Dev A."""

import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import Repository, User
from app.routers._contract import NOT_FOUND, UNAUTHORIZED, call_github, not_implemented, owned_repo
from app.schemas import ConnectRepo, Finding, Repo, TrendPoint
from app.schemas.api import FindingState, ScannerName, Severity
from app.security import current_user, decrypt, encrypt
from app.services import github
from app.services.scans import queue_scan, repo_out

router = APIRouter(tags=["repos"])


def _webhook_url() -> str:
    url = get_settings().webhook_url
    if not url:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "WEBHOOK_URL is not configured")
    return url


@router.get("/repos", response_model=list[Repo], responses=UNAUTHORIZED)
def list_repos(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[Repo]:
    repos = db.scalars(
        select(Repository)
        .where(Repository.user_id == user.id, Repository.active.is_(True))
        .order_by(Repository.full_name)
    )
    return [repo_out(db, r) for r in repos]


@router.post(
    "/repos",
    response_model=Repo,
    status_code=201,
    responses={**UNAUTHORIZED, 403: {"description": "No admin rights on the repository"}},
)
def connect_repo(
    body: ConnectRepo, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Repo:
    """Install the webhook and queue an initial scan."""
    hook_url = _webhook_url()
    token = decrypt(user.access_token)
    gh = call_github(github.get_repo, token, body.github_repo_id)
    if not gh.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You need admin rights on this repository")

    repo = db.scalar(
        select(Repository).where(Repository.user_id == user.id, Repository.github_repo_id == gh.id)
    )
    if repo is not None and repo.active:
        return repo_out(db, repo)

    secret = secrets.token_hex(32)
    hook_id = call_github(github.create_push_hook, token, gh.full_name, hook_url, secret)
    if repo is None:
        repo = Repository(user_id=user.id, github_repo_id=gh.id, webhook_secret="")
        db.add(repo)
    repo.full_name = gh.full_name
    repo.default_branch = gh.default_branch
    repo.webhook_id = hook_id
    repo.webhook_secret = encrypt(secret)
    repo.active = True
    db.flush()

    try:
        sha = github.branch_head(token, gh.full_name, gh.default_branch)
    except github.GitHubError:
        sha = None  # empty repository: the first push will queue a scan
    if sha:
        queue_scan(db, repo, sha, gh.default_branch, "initial")
    db.commit()
    return repo_out(db, repo)


@router.get("/repos/{repo_id}", response_model=Repo, responses={**UNAUTHORIZED, **NOT_FOUND})
def get_repo(
    repo_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Repo:
    return repo_out(db, owned_repo(db, user, repo_id))


@router.delete("/repos/{repo_id}", status_code=204, responses={**UNAUTHORIZED, **NOT_FOUND})
def disconnect_repo(
    repo_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> None:
    """Remove the webhook and stop monitoring. Scan history is kept."""
    repo = owned_repo(db, user, repo_id)
    if repo.webhook_id is not None:
        call_github(github.delete_hook, decrypt(user.access_token), repo.full_name, repo.webhook_id)
    repo.webhook_id = None
    repo.active = False
    db.commit()


@router.get(
    "/repos/{repo_id}/findings",
    response_model=list[Finding],
    responses={**UNAUTHORIZED, **NOT_FOUND},
)
def list_findings(
    repo_id: int,
    severity: Severity | None = None,
    scanner: ScannerName | None = None,
    state: FindingState | None = None,
) -> list[Finding]:
    """Findings of the latest finished scan, including fixed ones. Filters are optional."""
    raise not_implemented()


@router.get(
    "/repos/{repo_id}/trends",
    response_model=list[TrendPoint],
    responses={**UNAUTHORIZED, **NOT_FOUND},
)
def list_trends(repo_id: int) -> list[TrendPoint]:
    """Finished scans, oldest first."""
    raise not_implemented()
