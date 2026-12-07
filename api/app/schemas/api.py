"""Response shapes agreed with Dev B (web/lib/api/contract-draft.ts, docs/HANDOFF_FOR_DEV_A.md)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Severity = Literal["critical", "high", "medium", "low"]
ScannerName = Literal["secrets", "deps", "sast"]
FindingState = Literal["new", "existing", "fixed"]
ScanStatus = Literal["queued", "running", "done", "failed"]
ScanTrigger = Literal["push", "manual", "initial"]


class Counts(BaseModel):
    """Open findings per severity. Fixed findings are not counted."""

    critical: int
    high: int
    medium: int
    low: int


class Scan(BaseModel):
    id: int
    repository_id: int
    commit_sha: str
    branch: str
    trigger: ScanTrigger
    status: ScanStatus
    score: int | None = Field(description="0-100, null until the scan is done")
    counts: Counts
    started_at: datetime | None
    finished_at: datetime | None
    error: str | None


class Repo(BaseModel):
    """GET /api/repos (list) and GET /api/repos/{id}."""

    id: int
    full_name: str
    default_branch: str
    active: bool
    scan_all_branches: bool = Field(
        description="Pushes to every branch are scanned, not only the default branch"
    )
    score: int | None = Field(description="Score of the default branch's latest finished scan")
    counts: Counts
    last_scan: Scan | None = Field(description="Default branch's most recent scan, any status")


class RepoUpdate(BaseModel):
    """Body of PATCH /api/repos/{id}."""

    scan_all_branches: bool


class Branch(BaseModel):
    """A branch of a monitored repository (GET /api/repos/{id}/branches)."""

    name: str
    head_sha: str
    is_default: bool
    last_scan: Scan | None = Field(description="This branch's most recent scan, any status")


class SkippedBranch(BaseModel):
    name: str
    reason: Literal["limit", "up_to_date", "cooldown"] = Field(
        description=(
            "limit: over the 20-branch cap; up_to_date: head already scanned; "
            "cooldown: scanned manually less than a minute ago"
        )
    )


class ScanAllResult(BaseModel):
    """POST /api/repos/{id}/scan-all: the queued scans and the branches left out."""

    queued: list[Scan]
    skipped: list[SkippedBranch]


class Finding(BaseModel):
    """A finding of the latest finished scan, including ones with state "fixed"."""

    id: int
    scan_id: int
    repository_id: int
    scanner: ScannerName
    rule_id: str
    severity: Severity
    title: str
    file_path: str
    line: int | None
    snippet: str = Field(description="Secrets are always redacted")
    remediation: str
    fingerprint: str
    state: FindingState


class TrendPoint(BaseModel):
    """One finished scan. GET /api/repos/{id}/trends returns these oldest first."""

    scan_id: int
    commit_sha: str
    finished_at: datetime
    score: int
    counts: Counts


class Summary(BaseModel):
    """GET /api/dashboard/summary: totals across the user's active repositories."""

    repositories: int
    score: int | None = Field(description="Lowest score across repos, null if none scanned")
    counts: Counts


class Me(BaseModel):
    id: int
    login: str
    avatar_url: str | None


class GithubRepo(BaseModel):
    """A repository the signed-in user can monitor (GET /api/github/repos)."""

    github_repo_id: int
    full_name: str
    default_branch: str
    private: bool
    connected: bool = Field(description="Already monitored by Veylith")


class ConnectRepo(BaseModel):
    """Body of POST /api/repos."""

    github_repo_id: int
