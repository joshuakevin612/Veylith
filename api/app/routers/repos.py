"""Monitored repositories: connect, list, disconnect. Owner: Dev A."""

import logging
import secrets

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import Finding as FindingRow
from app.models import FindingTriage, Repository, User
from app.models import Scan as ScanRow
from app.routers._contract import NOT_FOUND, UNAUTHORIZED, call_github, owned_repo
from app.schemas import (
    Branch,
    ConnectRepo,
    Disconnected,
    Finding,
    Repo,
    RepoUpdate,
    TrendPoint,
    TriageClear,
    TriageUpdate,
)
from app.schemas.api import FindingState, ScannerName, Severity
from app.security import current_user, decrypt, encrypt
from app.services import github
from app.services.catchup import catch_up
from app.services.scans import counts_of, latest_scan, queue_scan, repo_out, scan_out
from app.services.triage import finding_out, rescore_latest, triage_by_fingerprint

router = APIRouter(tags=["repos"])
log = logging.getLogger(__name__)


def _webhook_url() -> str:
    url = get_settings().webhook_url
    if not url:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "WEBHOOK_URL is not configured")
    return url


@router.get("/repos", response_model=list[Repo], responses=UNAUTHORIZED)
def list_repos(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[Repo]:
    repos = db.scalars(
        select(Repository)
        .where(Repository.user_id == user.id, Repository.active.is_(True))
        .order_by(Repository.full_name)
    )
    repos = list(repos)
    catch_up(db, user, repos)
    return [repo_out(db, r) for r in repos]


@router.post(
    "/repos",
    response_model=Repo,
    status_code=201,
    responses={**UNAUTHORIZED, 403: {"description": "No admin rights on the repository"}},
)
def connect_repo(
    body: ConnectRepo, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Repo:
    """Install the webhook and queue an initial scan."""
    hook_url = _webhook_url()
    token = decrypt(user.access_token)
    gh = call_github(github.get_repo, token, body.github_repo_id)
    if not gh.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You need admin rights on this repository")

    repo = db.scalar(
        select(Repository).where(Repository.user_id == user.id, Repository.github_repo_id == gh.id)
    )
    if repo is not None and repo.active:
        return repo_out(db, repo)

    secret = secrets.token_hex(32)
    hook_id = call_github(github.create_push_hook, token, gh.full_name, hook_url, secret)
    if repo is None:
        repo = Repository(user_id=user.id, github_repo_id=gh.id, webhook_secret="")
        db.add(repo)
    repo.full_name = gh.full_name
    repo.default_branch = gh.default_branch
    repo.webhook_id = hook_id
    repo.webhook_secret = encrypt(secret)
    repo.active = True
    db.flush()

    try:
        sha = github.branch_head(token, gh.full_name, gh.default_branch)
    except github.GitHubError:
        sha = None  # empty repository: the first push will queue a scan
    if sha:
        queue_scan(db, repo, sha, gh.default_branch, "initial")
    db.commit()
    return repo_out(db, repo)


@router.get("/repos/{repo_id}", response_model=Repo, responses={**UNAUTHORIZED, **NOT_FOUND})
def get_repo(
    repo_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Repo:
    return repo_out(db, owned_repo(db, user, repo_id))


@router.patch("/repos/{repo_id}", response_model=Repo, responses={**UNAUTHORIZED, **NOT_FOUND})
def update_repo(
    repo_id: int,
    body: RepoUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Repo:
    """Turn scanning of pushes to every branch on or off (off by default)."""
    repo = owned_repo(db, user, repo_id)
    repo.scan_all_branches = body.scan_all_branches
    db.commit()
    return repo_out(db, repo)


@router.get(
    "/repos/{repo_id}/branches",
    response_model=list[Branch],
    responses={**UNAUTHORIZED, **NOT_FOUND},
)
def list_branches(
    repo_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> list[Branch]:
    """The repository's branches with their head commit and last scan. Default branch first."""
    repo = owned_repo(db, user, repo_id)
    branches = call_github(github.list_branches, decrypt(user.access_token), repo.full_name)
    branches.sort(key=lambda b: b.name != repo.default_branch)
    newest_per_branch = (
        select(func.max(ScanRow.id))
        .where(ScanRow.repository_id == repo.id)
        .group_by(ScanRow.branch)
    )
    last_by_branch = {
        row.branch: row
        for row in db.scalars(select(ScanRow).where(ScanRow.id.in_(newest_per_branch)))
    }
    return [
        Branch(
            name=b.name,
            head_sha=b.sha,
            is_default=b.name == repo.default_branch,
            last_scan=scan_out(last_by_branch[b.name]) if b.name in last_by_branch else None,
        )
        for b in branches
    ]


BRANCH_QUERY = Query(None, description="Branch name; the default branch when omitted")


@router.delete(
    "/repos/{repo_id}", response_model=Disconnected, responses={**UNAUTHORIZED, **NOT_FOUND}
)
def disconnect_repo(
    repo_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Disconnected:
    """Remove the webhook and stop monitoring. Scan history is kept.

    The repository is disconnected even when GitHub refuses to delete the webhook;
    `webhook_removed` is then false and `message` says to remove it by hand.
    """
    repo = owned_repo(db, user, repo_id)
    removed = True
    if repo.webhook_id is not None:
        try:
            github.delete_hook(decrypt(user.access_token), repo.full_name, repo.webhook_id)
        except (github.GitHubError, httpx.HTTPError, OSError, RuntimeError) as exc:
            log.warning("disconnect: hook of repo %s not removed: %s", repo.id, type(exc).__name__)
            removed = False
    repo.webhook_id = None
    repo.active = False
    db.commit()
    if removed:
        return Disconnected(webhook_removed=True, message=None)
    return Disconnected(
        webhook_removed=False,
        message=(
            "Veylith stopped monitoring this repository, but GitHub did not let it remove "
            "the webhook. Delete it by hand in the repository's Settings > Webhooks."
        ),
    )


SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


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
    branch: str | None = BRANCH_QUERY,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[Finding]:
    """Findings of the branch's latest finished scan, including fixed ones. Filters are optional."""
    repo = owned_repo(db, user, repo_id)
    done = latest_scan(db, repo.id, branch or repo.default_branch, done_only=True)
    if done is None:
        return []
    query = select(FindingRow).where(FindingRow.scan_id == done.id)
    if severity:
        query = query.where(FindingRow.severity == severity)
    if scanner:
        query = query.where(FindingRow.scanner == scanner)
    if state:
        query = query.where(FindingRow.state == state)
    rows = sorted(
        db.scalars(query),
        key=lambda f: (f.state == "fixed", SEVERITY_ORDER[f.severity], f.file_path, f.line or 0),
    )
    triaged = triage_by_fingerprint(db, repo.id)
    return [finding_out(f, triaged.get(f.fingerprint)) for f in rows]


def _findings_by_id(db: Session, repo: Repository, ids: list[int]) -> list[FindingRow]:
    """The requested findings of this repository, or 404 if any ID is not one of them."""
    wanted = set(ids)
    rows = list(
        db.scalars(
            select(FindingRow).where(FindingRow.id.in_(wanted), FindingRow.repository_id == repo.id)
        )
    )
    if len(rows) != len(wanted):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Finding not found")
    return sorted(rows, key=lambda f: f.id)


@router.put(
    "/repos/{repo_id}/triage",
    response_model=list[Finding],
    responses={**UNAUTHORIZED, **NOT_FOUND},
)
def triage_findings(
    repo_id: int,
    body: TriageUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[Finding]:
    """Ignore findings or mark them false positives. Returns the updated findings.

    The decision is stored per problem (fingerprint), so it covers every branch and
    survives rescans. Counts and score of each branch's latest scan are recomputed.
    An ID that is not a finding of this repository answers 404.
    """
    repo = owned_repo(db, user, repo_id)
    rows = _findings_by_id(db, repo, body.finding_ids)
    existing = triage_by_fingerprint(db, repo.id)
    for fingerprint in {f.fingerprint for f in rows}:
        decision = existing.get(fingerprint)
        if decision is None:
            decision = FindingTriage(repository_id=repo.id, fingerprint=fingerprint)
            db.add(decision)
        decision.status = body.status
        decision.note = body.note
    db.flush()
    rescore_latest(db, repo.id)
    db.commit()
    triaged = triage_by_fingerprint(db, repo.id)
    return [finding_out(f, triaged.get(f.fingerprint)) for f in rows]


@router.delete(
    "/repos/{repo_id}/triage",
    response_model=list[Finding],
    responses={**UNAUTHORIZED, **NOT_FOUND},
)
def clear_triage(
    repo_id: int,
    body: TriageClear,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[Finding]:
    """Undo triage of findings. Returns the updated findings."""
    repo = owned_repo(db, user, repo_id)
    rows = _findings_by_id(db, repo, body.finding_ids)
    db.execute(
        delete(FindingTriage).where(
            FindingTriage.repository_id == repo.id,
            FindingTriage.fingerprint.in_({f.fingerprint for f in rows}),
        )
    )
    db.flush()
    rescore_latest(db, repo.id)
    db.commit()
    return [finding_out(f, None) for f in rows]


@router.get(
    "/repos/{repo_id}/trends",
    response_model=list[TrendPoint],
    responses={**UNAUTHORIZED, **NOT_FOUND},
)
def list_trends(
    repo_id: int,
    branch: str | None = BRANCH_QUERY,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[TrendPoint]:
    """The branch's finished scans, oldest first (the last 100)."""
    repo = owned_repo(db, user, repo_id)
    rows = db.scalars(
        select(ScanRow)
        .where(
            ScanRow.repository_id == repo.id,
            ScanRow.branch == (branch or repo.default_branch),
            ScanRow.status == "done",
        )
        .order_by(ScanRow.id.desc())
        .limit(100)
    ).all()
    return [
        TrendPoint(
            scan_id=s.id,
            commit_sha=s.commit_sha,
            finished_at=s.finished_at,
            score=s.score or 0,
            counts=counts_of(s),
        )
        for s in reversed(rows)
    ]
