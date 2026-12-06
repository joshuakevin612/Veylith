"""Scans: history and manual trigger. Owner: Dev A."""

from fastapi import APIRouter

from app.routers._contract import NOT_FOUND, UNAUTHORIZED, not_implemented
from app.schemas import Scan

router = APIRouter(tags=["scans"])


@router.get(
    "/repos/{repo_id}/scans", response_model=list[Scan], responses={**UNAUTHORIZED, **NOT_FOUND}
)
def list_scans(repo_id: int) -> list[Scan]:
    """All scans of a repository, newest first."""
    raise not_implemented()


@router.post(
    "/repos/{repo_id}/scan",
    response_model=Scan,
    status_code=202,
    responses={**UNAUTHORIZED, **NOT_FOUND},
)
def start_scan(repo_id: int) -> Scan:
    """Queue a manual scan of the default branch's HEAD. Returns the queued scan."""
    raise not_implemented()


@router.get("/scans/{scan_id}", response_model=Scan, responses={**UNAUTHORIZED, **NOT_FOUND})
def get_scan(scan_id: int) -> Scan:
    raise not_implemented()
