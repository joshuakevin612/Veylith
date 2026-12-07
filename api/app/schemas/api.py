"""Response shapes agreed with Dev B (web/lib/api/contract-draft.ts, docs/HANDOFF_FOR_DEV_A.md)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, SecretStr

Severity = Literal["critical", "high", "medium", "low"]
ScannerName = Literal["secrets", "deps", "sast"]
FindingState = Literal["new", "existing", "fixed"]
ScanStatus = Literal["queued", "running", "done", "failed"]
ScanTrigger = Literal["push", "manual", "initial"]
Confidence = Literal["high", "medium", "low"]
TriageStatus = Literal["ignored", "false_positive"]


class Counts(BaseModel):
    """Open findings per severity. Fixed and triaged findings are not counted."""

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


class Triage(BaseModel):
    """A user's decision on a problem. It applies to every branch and survives rescans."""

    status: TriageStatus
    note: str | None
    created_at: datetime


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
    confidence: Confidence = Field(
        description="How sure the rule is. Low-confidence findings never fail a PR check"
    )
    triage: Triage | None = Field(
        description="Set when the user ignored it or marked it a false positive. "
        "Triaged findings are left out of counts and score"
    )


class TriageUpdate(BaseModel):
    """Body of PUT /api/repos/{id}/triage: one finding or a whole group."""

    finding_ids: list[int] = Field(min_length=1, max_length=500)
    status: TriageStatus
    note: str | None = Field(None, max_length=500)


class TriageClear(BaseModel):
    """Body of DELETE /api/repos/{id}/triage (undo)."""

    finding_ids: list[int] = Field(min_length=1, max_length=500)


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
    has_personal_token: bool = Field(
        description="GitHub calls use the user's own token instead of the sign-in token"
    )


class GithubTokenIn(BaseModel):
    """Body of PUT /api/me/github-token. The token is never returned or logged."""

    token: SecretStr = Field(
        min_length=1,
        max_length=255,
        description="Fine-grained personal access token of the signed-in GitHub user",
    )


class GithubRepo(BaseModel):
    """A repository the signed-in user can monitor (GET /api/github/repos)."""

    github_repo_id: int
    full_name: str
    default_branch: str
    private: bool
    connected: bool = Field(description="Already monitored by Veylith")


class Disconnected(BaseModel):
    """DELETE /api/repos/{id}: the repository is no longer monitored."""

    webhook_removed: bool = Field(description="False when GitHub refused to delete the webhook")
    message: str | None = Field(description="What to do by hand, when something could not be done")


class ConnectRepo(BaseModel):
    """Body of POST /api/repos."""

    github_repo_id: int
