"""Triage: a user's "ignored" or "false positive" decision per problem. Owner: Dev A.

Decisions are keyed on (repository, fingerprint), so they cover every branch and
survive rescans. Triaged findings are left out of counts and score.
"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Finding, FindingTriage, Scan
from app.schemas import Finding as FindingOut
from app.schemas import Triage
from app.services.scoring import score

SEVERITIES = ("critical", "high", "medium", "low")


def triage_by_fingerprint(db: Session, repo_id: int) -> dict[str, FindingTriage]:
    rows = db.scalars(select(FindingTriage).where(FindingTriage.repository_id == repo_id))
    return {row.fingerprint: row for row in rows}


def open_counts(findings: list[Finding], triaged: set[str] | dict) -> dict[str, int]:
    """Open findings per severity: not fixed and not triaged."""
    counts = dict.fromkeys(SEVERITIES, 0)
    for f in findings:
        if f.state != "fixed" and f.fingerprint not in triaged:
            counts[f.severity] += 1
    return counts


def apply_counts(scan: Scan, counts: dict[str, int]) -> None:
    scan.critical, scan.high = counts["critical"], counts["high"]
    scan.medium, scan.low = counts["medium"], counts["low"]
    scan.score = score(counts)


def rescore_latest(db: Session, repo_id: int) -> None:
    """Recompute counts and score of each branch's latest finished scan.

    Older scans keep their numbers, so earlier trend points do not change.
    """
    latest_ids = (
        select(func.max(Scan.id))
        .where(Scan.repository_id == repo_id, Scan.status == "done")
        .group_by(Scan.branch)
    )
    triaged = triage_by_fingerprint(db, repo_id)
    for scan in db.scalars(select(Scan).where(Scan.id.in_(latest_ids))):
        findings = list(db.scalars(select(Finding).where(Finding.scan_id == scan.id)))
        apply_counts(scan, open_counts(findings, triaged))


def finding_out(f: Finding, triage: FindingTriage | None) -> FindingOut:
    return FindingOut(
        id=f.id,
        scan_id=f.scan_id,
        repository_id=f.repository_id,
        scanner=f.scanner,
        rule_id=f.rule_id,
        severity=f.severity,
        title=f.title,
        file_path=f.file_path,
        line=f.line,
        snippet=f.snippet,
        remediation=f.remediation,
        fingerprint=f.fingerprint,
        state=f.state,
        confidence=f.confidence or "medium",
        triage=(
            Triage(status=triage.status, note=triage.note, created_at=triage.created_at)
            if triage is not None
            else None
        ),
    )
