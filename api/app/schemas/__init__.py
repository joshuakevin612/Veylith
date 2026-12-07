"""Pydantic request and response models for the REST API (CONTRACT 2). Owner: Dev A.

These describe JSON on the wire only. Database tables live in app/models/.
Changing anything here changes api/openapi.json, so it is a contract change.
"""

from app.schemas.api import (
    Branch,
    ConnectRepo,
    Counts,
    Finding,
    FindingState,
    GithubRepo,
    Me,
    Repo,
    RepoUpdate,
    Scan,
    ScanAllResult,
    ScannerName,
    ScanStatus,
    ScanTrigger,
    Severity,
    SkippedBranch,
    Summary,
    TrendPoint,
)

__all__ = [
    "Branch",
    "ConnectRepo",
    "Counts",
    "Finding",
    "FindingState",
    "GithubRepo",
    "Me",
    "Repo",
    "RepoUpdate",
    "Scan",
    "ScanAllResult",
    "SkippedBranch",
    "ScanStatus",
    "ScanTrigger",
    "ScannerName",
    "Severity",
    "Summary",
    "TrendPoint",
]
