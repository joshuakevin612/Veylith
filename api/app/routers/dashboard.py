"""Totals across all of the user's repositories. Owner: Dev A."""

from fastapi import APIRouter

from app.routers._contract import UNAUTHORIZED, not_implemented
from app.schemas import Summary

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/summary", response_model=Summary, responses=UNAUTHORIZED)
def summary() -> Summary:
    raise not_implemented()
