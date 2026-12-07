"""Scan worker: claims queued scans from Postgres and runs the scanners. Owner: Dev A.

Postgres is the queue: a scan row with status "queued" is a job, claimed with
SELECT ... FOR UPDATE SKIP LOCKED so two workers never take the same one.
Runs inside the API process when RUN_WORKER=1, or alone: python -m app.worker
"""

import logging
import multiprocessing
import tempfile
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import Finding, Repository, Scan, User, WebhookDelivery
from app.security import PersonalToken, github_token
from app.services import github, status
from app.services.scans import baseline_scan, prune_findings
from app.services.scoring import classify
from app.services.tarball import UnsafeArchiveError, extract
from app.services.triage import apply_counts, triage_by_fingerprint

log = logging.getLogger("veylith.worker")

MAX_ARCHIVE_BYTES = 100 * 2**20
SCAN_TIMEOUT_SECONDS = 300
STALE_AFTER = timedelta(minutes=30)
KEEP_DELIVERIES = timedelta(days=7)
CLEANUP_EVERY = timedelta(days=1)
POLL_SECONDS = 3.0
SEVERITIES = ("critical", "high", "medium", "low")


class ScanTimeoutError(Exception):
    pass


def _scan_in_child(repo_dir: str) -> list[dict]:
    """Runs in a separate process so a stuck scan can be killed."""
    from app.scanners import run_scan

    return [f.model_dump() for f in run_scan(Path(repo_dir))]


def run_scanners(repo_dir: Path) -> list[dict]:
    """run_scan in a child process with an overall time limit."""
    ctx = multiprocessing.get_context("spawn")
    with ctx.Pool(processes=1) as pool:
        result = pool.apply_async(_scan_in_child, (str(repo_dir),))
        try:
            return result.get(timeout=SCAN_TIMEOUT_SECONDS)
        except multiprocessing.TimeoutError as exc:
            pool.terminate()
            raise ScanTimeoutError from exc


# Swappable in tests (a spawned child would not see monkeypatches).
SCAN_RUNNER: Callable[[Path], list[dict]] = run_scanners


def _safe_error(exc: BaseException, personal: bool = False) -> str:
    """A message that can be stored and shown. Never str() of an unknown exception:
    it could carry file content from the scanned repository."""
    if isinstance(exc, UnsafeArchiveError | github.TooLargeError):
        return str(exc)
    if isinstance(exc, ScanTimeoutError):
        return f"scan took longer than {SCAN_TIMEOUT_SECONDS} seconds"
    if personal and isinstance(exc, github.GitHubAuthError | github.GitHubForbiddenError):
        return "GitHub rejected your personal token; replace or remove it in Settings"
    if isinstance(exc, github.GitHubAuthError):
        return "GitHub access expired; sign in again"
    if isinstance(exc, github.GitHubError):
        return "could not download the repository from GitHub"
    if isinstance(exc, httpx.HTTPError):
        # The deps scanner raises when OSV.dev is unreachable; never treat that as clean.
        return "a scanner could not reach its online database (OSV.dev); try again later"
    return "scan failed (internal error)"


def claim_next(db: Session) -> Scan | None:
    scan = db.scalar(
        select(Scan)
        .where(Scan.status == "queued")
        .order_by(Scan.created_at, Scan.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if scan is None:
        db.rollback()
        return None
    scan.status = "running"
    scan.started_at = datetime.now(UTC)
    db.commit()
    return scan


def save_results(db: Session, scan: Scan, raw: list[dict], default_branch: str) -> None:
    """Store findings with new/existing state, carry over fixed ones, score the scan.

    The diff is against the previous finished scan of the same branch; a branch's first
    scan is compared with the default branch (see services.scans.baseline_scan).
    """
    previous_scan = baseline_scan(db, scan, default_branch)
    previous: list[Finding] = []
    if previous_scan is not None:
        previous = list(
            db.scalars(
                select(Finding)
                .where(Finding.scan_id == previous_scan.id, Finding.state != "fixed")
                .order_by(Finding.id)
            )
        )

    states, gone = classify((f["fingerprint"] for f in raw), (f.fingerprint for f in previous))
    triaged = triage_by_fingerprint(db, scan.repository_id)
    counts = dict.fromkeys(SEVERITIES, 0)
    for data, state in zip(raw, states, strict=True):
        db.add(Finding(scan_id=scan.id, repository_id=scan.repository_id, state=state, **data))
        if data["fingerprint"] not in triaged:
            counts[data["severity"]] += 1

    for old in previous:
        if gone[old.fingerprint] > 0:
            gone[old.fingerprint] -= 1
            db.add(
                Finding(
                    scan_id=scan.id,
                    repository_id=scan.repository_id,
                    scanner=old.scanner,
                    rule_id=old.rule_id,
                    severity=old.severity,
                    title=old.title,
                    file_path=old.file_path,
                    line=old.line,
                    snippet=old.snippet,
                    remediation=old.remediation,
                    fingerprint=old.fingerprint,
                    confidence=old.confidence,
                    state="fixed",
                )
            )

    apply_counts(scan, counts)
    scan.status = "done"
    scan.error = None
    scan.finished_at = datetime.now(UTC)


def process(db: Session, scan: Scan) -> None:
    scan_id = scan.id
    repo = db.get(Repository, scan.repository_id)
    user = db.get(User, repo.user_id) if repo else None
    token: str | None = None
    checks = repo is not None and status.enabled(repo)
    try:
        if repo is None or user is None:
            raise github.GitHubError("repository no longer connected")
        token = github_token(user)
        if checks:
            status.post(token, repo, scan, "pending", "Veylith is scanning this commit")
        with tempfile.TemporaryDirectory(prefix="veylith-") as tmp:
            archive = Path(tmp) / "repo.tar.gz"
            github.download_tarball(
                token, repo.full_name, scan.commit_sha, archive, MAX_ARCHIVE_BYTES
            )
            root = extract(archive, Path(tmp) / "src")
            archive.unlink()
            raw = SCAN_RUNNER(root)
        save_results(db, scan, raw, repo.default_branch)
        db.flush()
        prune_findings(db, scan.repository_id, scan.branch)
        db.commit()
        log.info("scan %s done: score %s", scan.id, scan.score)
    except Exception as exc:  # noqa: BLE001 - any failure must end as "failed", never as clean
        db.rollback()
        scan = db.get(Scan, scan_id)
        scan.status = "failed"
        scan.error = _safe_error(exc, isinstance(token, PersonalToken))
        scan.finished_at = datetime.now(UTC)
        db.commit()
        log.warning("scan %s failed: %s", scan_id, type(exc).__name__)
        if checks and token:
            status.post(token, repo, scan, "error", f"Scan failed: {scan.error}")
        return
    if checks:
        state, description = status.verdict(db, scan)
        status.post(token, repo, scan, state, description)


def run_once(make_session: Callable[[], Session] = SessionLocal) -> bool:
    """Process one queued scan. Returns False when the queue was empty."""
    with make_session() as db:
        scan = claim_next(db)
        if scan is None:
            return False
        process(db, scan)
        return True


def fail_stale(make_session: Callable[[], Session] = SessionLocal) -> int:
    """Scans left "running" by a crashed worker are marked failed."""
    cutoff = datetime.now(UTC) - STALE_AFTER
    with make_session() as db:
        result = db.execute(
            update(Scan)
            .where(Scan.status == "running", Scan.started_at < cutoff)
            .values(
                status="failed",
                error="worker stopped during the scan",
                finished_at=datetime.now(UTC),
            )
        )
        db.commit()
        return result.rowcount or 0


def prune_deliveries(make_session: Callable[[], Session] = SessionLocal) -> int:
    """Forget webhook delivery IDs older than a week (GitHub does not retry that late)."""
    cutoff = datetime.now(UTC) - KEEP_DELIVERIES
    with make_session() as db:
        result = db.execute(delete(WebhookDelivery).where(WebhookDelivery.received_at < cutoff))
        db.commit()
        return result.rowcount or 0


def run_forever(stop: threading.Event) -> None:
    log.info("worker started")
    fail_stale()
    last_cleanup: datetime | None = None
    while not stop.is_set():
        try:
            now = datetime.now(UTC)
            if last_cleanup is None or now - last_cleanup >= CLEANUP_EVERY:
                last_cleanup = now
                log.info("pruned %s old webhook deliveries", prune_deliveries())
            busy = run_once()
        except Exception as exc:  # noqa: BLE001 - keep the loop alive (e.g. database restart)
            log.error("worker loop error: %s", type(exc).__name__)
            busy = False
        if not busy:
            stop.wait(POLL_SECONDS)
    log.info("worker stopped")


def start_in_background() -> threading.Event:
    stop = threading.Event()
    threading.Thread(target=run_forever, args=(stop,), name="veylith-worker", daemon=True).start()
    return stop


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_forever(threading.Event())
