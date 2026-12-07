"""Scans: history and manual trigger. Owner: Dev A."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Repository, User
from app.models import Scan as ScanRow
from app.routers._contract import (
    NOT_FOUND,
    UNAUTHORIZED,
    call_github,
    not_implemented,
    owned_repo,
)
from app.schemas import Scan, ScanAllResult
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
    repo_id: int,
    branch: str | None = Query(None, description="Only this branch; every branch when omitted"),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[Scan]:
    """Scans of a repository, newest first (at most 100)."""
    repo = owned_repo(db, user, repo_id)
    if branch is not None:
        raise not_implemented()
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
    repo_id: int,
    branch: str | None = Query(None, description="Branch to scan; the default branch if omitted"),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Scan:
    """Queue a manual scan of a branch's HEAD. Returns the queued scan.

    If a scan of that branch is already queued or running, that one is returned instead.
    The one-minute cooldown is per branch.
    """
    repo = owned_repo(db, user, repo_id)
    if branch is not None:
        raise not_implemented()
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


@router.post(
    "/repos/{repo_id}/scan-all",
    response_model=ScanAllResult,
    status_code=202,
    responses={**UNAUTHORIZED, **NOT_FOUND},
)
def scan_all_branches(
    repo_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> ScanAllResult:
    """Queue a manual scan of every branch, at most 20 (default branch first).

    Branches over the cap, already scanned at their head, or in their cooldown are
    listed in `skipped`.
    """
    owned_repo(db, user, repo_id)
    raise not_implemented()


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
