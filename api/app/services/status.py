"""Commit statuses, so pull requests show a Veylith check. Owner: Dev A.

Only for repositories with the all-branches switch on: a PR's branch is scanned only
then. PRs from forks are not covered (their commits are never pushed to the repo).
Posting a status is best effort and never changes the scan's own result.
"""

import logging
from urllib.parse import quote

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Finding, Repository, Scan
from app.services import github
from app.services.triage import triage_by_fingerprint

log = logging.getLogger(__name__)

BLOCKING = ("critical", "high")


def enabled(repo: Repository) -> bool:
    return bool(repo.scan_all_branches)


def results_url(repo: Repository, branch: str) -> str:
    return f"{get_settings().web_url}/dashboard/repos/{repo.id}?branch={quote(branch, safe='')}"


def blocking_findings(db: Session, scan: Scan) -> int:
    """New critical or high findings that are neither triaged nor low confidence."""
    triaged = triage_by_fingerprint(db, scan.repository_id)
    rows = db.scalars(
        select(Finding).where(
            Finding.scan_id == scan.id,
            Finding.state == "new",
            Finding.severity.in_(BLOCKING),
            Finding.confidence != "low",
        )
    )
    return sum(1 for f in rows if f.fingerprint not in triaged)


def verdict(db: Session, scan: Scan) -> tuple[str, str]:
    """(state, description) for a finished scan."""
    blocking = blocking_findings(db, scan)
    if blocking:
        noun = "finding" if blocking == 1 else "findings"
        return "failure", f"{blocking} new critical or high {noun}"
    return "success", f"No new critical or high findings (score {scan.score})"


def post(token: str, repo: Repository, scan: Scan, state: str, description: str) -> None:
    """Set the status; failures are logged and ignored."""
    try:
        github.create_status(
            token,
            repo.full_name,
            scan.commit_sha,
            state,
            description,
            results_url(repo, scan.branch),
        )
    except (github.GitHubError, httpx.HTTPError, OSError) as exc:
        log.warning("status for scan %s not posted: %s", scan.id, type(exc).__name__)
