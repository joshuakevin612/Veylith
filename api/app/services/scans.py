"""Queueing scans and shaping scan/repo rows for the API. Owner: Dev A."""

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Finding, Repository, Scan
from app.schemas import Counts, Repo
from app.schemas import Scan as ScanOut

# Findings are kept for this many finished scans per repository and branch. Older scans
# keep their row (score and counts for the trend chart) but lose their findings.
KEEP_FINDINGS_FOR_SCANS = 20


def queue_scan(db: Session, repo: Repository, commit_sha: str, branch: str, trigger: str) -> Scan:
    """Add a queued scan, unless this commit of this branch is already queued or running."""
    pending = db.scalar(
        select(Scan).where(
            Scan.repository_id == repo.id,
            Scan.branch == branch,
            Scan.commit_sha == commit_sha,
            Scan.status.in_(("queued", "running")),
        )
    )
    if pending is not None:
        return pending
    scan = Scan(repository_id=repo.id, commit_sha=commit_sha, branch=branch, trigger=trigger)
    db.add(scan)
    db.flush()
    return scan


def counts_of(scan: Scan | None) -> Counts:
    if scan is None:
        return Counts(critical=0, high=0, medium=0, low=0)
    return Counts(critical=scan.critical, high=scan.high, medium=scan.medium, low=scan.low)


def scan_out(scan: Scan) -> ScanOut:
    return ScanOut(
        id=scan.id,
        repository_id=scan.repository_id,
        commit_sha=scan.commit_sha,
        branch=scan.branch,
        trigger=scan.trigger,
        status=scan.status,
        score=scan.score,
        counts=counts_of(scan),
        started_at=scan.started_at,
        finished_at=scan.finished_at,
        error=scan.error,
    )


def latest_scan(
    db: Session, repo_id: int, branch: str | None, done_only: bool = False
) -> Scan | None:
    """Newest scan of one branch (`branch=None` means any branch)."""
    query = select(Scan).where(Scan.repository_id == repo_id)
    if branch is not None:
        query = query.where(Scan.branch == branch)
    if done_only:
        query = query.where(Scan.status == "done")
    return db.scalar(query.order_by(Scan.id.desc()).limit(1))


def baseline_scan(db: Session, scan: Scan, default_branch: str) -> Scan | None:
    """The finished scan a new scan is diffed against.

    The previous finished scan of the same branch. A branch's first scan is compared
    with the default branch, so two other branches never diff against each other.
    """
    query = select(Scan).where(
        Scan.repository_id == scan.repository_id, Scan.status == "done", Scan.id != scan.id
    )
    same = db.scalar(query.where(Scan.branch == scan.branch).order_by(Scan.id.desc()).limit(1))
    if same is not None or scan.branch == default_branch:
        return same
    return db.scalar(query.where(Scan.branch == default_branch).order_by(Scan.id.desc()).limit(1))


def prune_findings(db: Session, repo_id: int, branch: str) -> None:
    """Drop findings of all but the newest finished scans of one branch."""
    old = (
        select(Scan.id)
        .where(Scan.repository_id == repo_id, Scan.branch == branch, Scan.status == "done")
        .order_by(Scan.id.desc())
        .offset(KEEP_FINDINGS_FOR_SCANS)
    )
    old_ids = list(db.scalars(old))
    if old_ids:
        db.execute(delete(Finding).where(Finding.scan_id.in_(old_ids)))


def repo_out(db: Session, repo: Repository) -> Repo:
    """Score, counts and last scan describe the default branch only."""
    done = latest_scan(db, repo.id, repo.default_branch, done_only=True)
    last = latest_scan(db, repo.id, repo.default_branch)
    return Repo(
        id=repo.id,
        full_name=repo.full_name,
        default_branch=repo.default_branch,
        active=repo.active,
        scan_all_branches=bool(repo.scan_all_branches),
        score=done.score if done else None,
        counts=counts_of(done),
        last_scan=scan_out(last) if last else None,
    )
