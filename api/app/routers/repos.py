"""Monitored repositories. Owner: Dev A."""

from fastapi import APIRouter

from app.routers._contract import NOT_FOUND, UNAUTHORIZED, not_implemented
from app.schemas import ConnectRepo, Finding, Repo, TrendPoint
from app.schemas.api import FindingState, ScannerName, Severity

router = APIRouter(tags=["repos"])


@router.get("/repos", response_model=list[Repo], responses=UNAUTHORIZED)
def list_repos() -> list[Repo]:
    raise not_implemented()


@router.post("/repos", response_model=Repo, status_code=201, responses=UNAUTHORIZED)
def connect_repo(body: ConnectRepo) -> Repo:
    """Install the webhook and queue an initial scan."""
    raise not_implemented()


@router.get("/repos/{repo_id}", response_model=Repo, responses={**UNAUTHORIZED, **NOT_FOUND})
def get_repo(repo_id: int) -> Repo:
    raise not_implemented()


@router.delete("/repos/{repo_id}", status_code=204, responses={**UNAUTHORIZED, **NOT_FOUND})
def disconnect_repo(repo_id: int) -> None:
    """Remove the webhook and stop monitoring."""
    raise not_implemented()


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
