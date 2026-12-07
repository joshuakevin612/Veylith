"""Totals across all of the user's repositories. Owner: Dev A."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Repository, User
from app.routers._contract import UNAUTHORIZED
from app.schemas import Counts, Summary
from app.security import current_user
from app.services.scans import latest_scan

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/summary", response_model=Summary, responses=UNAUTHORIZED)
def summary(user: User = Depends(current_user), db: Session = Depends(get_db)) -> Summary:
    """Open findings summed over active repos; score is the lowest repo score."""
    repos = db.scalars(
        select(Repository).where(Repository.user_id == user.id, Repository.active.is_(True))
    ).all()
    totals = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    scores: list[int] = []
    for repo in repos:
        done = latest_scan(db, repo.id, repo.default_branch, done_only=True)
        if done is None:
            continue
        scores.append(done.score or 0)
        for key in totals:
            totals[key] += getattr(done, key)
    return Summary(
        repositories=len(repos), score=min(scores) if scores else None, counts=Counts(**totals)
    )
