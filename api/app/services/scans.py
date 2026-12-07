"""Queueing scans and shaping scan/repo rows for the API. Owner: Dev A."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Repository, Scan
from app.schemas import Counts, Repo
from app.schemas import Scan as ScanOut


def queue_scan(db: Session, repo: Repository, commit_sha: str, branch: str, trigger: str) -> Scan:
    """Add a queued scan, unless the same commit is already queued or running."""
    pending = db.scalar(
        select(Scan).where(
            Scan.repository_id == repo.id,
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


def latest_scan(db: Session, repo_id: int, done_only: bool = False) -> Scan | None:
    query = select(Scan).where(Scan.repository_id == repo_id)
    if done_only:
        query = query.where(Scan.status == "done")
    return db.scalar(query.order_by(Scan.id.desc()).limit(1))


def repo_out(db: Session, repo: Repository) -> Repo:
    done = latest_scan(db, repo.id, done_only=True)
    last = latest_scan(db, repo.id)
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
