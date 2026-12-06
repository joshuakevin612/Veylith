"""Scans: history and manual trigger. Owner: Dev A."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Repository, User
from app.models import Scan as ScanRow
from app.routers._contract import NOT_FOUND, UNAUTHORIZED, call_github, owned_repo
from app.schemas import Scan
from app.security import current_user, decrypt
from app.services import github
from app.services.scans import latest_scan, queue_scan, scan_out

router = APIRouter(tags=["scans"])

MANUAL_SCAN_COOLDOWN = timedelta(seconds=60)
TOO_MANY = {429: {"description": "A manual scan was started less than a minute ago"}}


@router.get(
    "/repos/{repo_id}/scans", response_model=list[Scan], responses={**UNAUTHORIZED, **NOT_FOUND}
)
def list_scans(
    repo_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> list[Scan]:
    """All scans of a repository, newest first (at most 100)."""
    repo = owned_repo(db, user, repo_id)
    rows = db.scalars(
        select(ScanRow)
        .where(ScanRow.repository_id == repo.id)
        .order_by(ScanRow.id.desc())
        .limit(100)
    )
    return [scan_out(s) for s in rows]


@router.post(
    "/repos/{repo_id}/scan",
    response_model=Scan,
    status_code=202,
    responses={**UNAUTHORIZED, **NOT_FOUND, **TOO_MANY},
)
def start_scan(
    repo_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Scan:
    """Queue a manual scan of the default branch's HEAD. Returns the queued scan.

    If a scan is already queued or running, that one is returned instead.
    """
    repo = owned_repo(db, user, repo_id)
    if not repo.active:
        raise HTTPException(status.HTTP_409_CONFLICT, "Repository is disconnected")
    last = latest_scan(db, repo.id)
    if last is not None and last.status in ("queued", "running"):
        return scan_out(last)
    recent = db.scalar(
        select(ScanRow.created_at)
        .where(ScanRow.repository_id == repo.id, ScanRow.trigger == "manual")
        .order_by(ScanRow.id.desc())
        .limit(1)
    )
    if recent is not None:
        recent = recent if recent.tzinfo else recent.replace(tzinfo=UTC)
        if datetime.now(UTC) - recent < MANUAL_SCAN_COOLDOWN:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Wait a minute between scans")

    sha = call_github(
        github.branch_head, decrypt(user.access_token), repo.full_name, repo.default_branch
    )
    scan = queue_scan(db, repo, sha, repo.default_branch, "manual")
    db.commit()
    return scan_out(scan)


@router.get("/scans/{scan_id}", response_model=Scan, responses={**UNAUTHORIZED, **NOT_FOUND})
def get_scan(
    scan_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Scan:
    scan = db.scalar(
        select(ScanRow)
        .join(Repository, Repository.id == ScanRow.repository_id)
        .where(ScanRow.id == scan_id, Repository.user_id == user.id)
    )
    if scan is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Scan not found")
    return scan_out(scan)
