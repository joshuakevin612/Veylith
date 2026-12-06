"""Shared bits for routers. Owner: Dev A."""

from typing import Any

from fastapi import HTTPException, status

UNAUTHORIZED: dict[int | str, dict[str, Any]] = {401: {"description": "Not signed in"}}
NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"description": "Not found for this user"}}


def not_implemented() -> HTTPException:
    """Placeholder so the contract can ship before the endpoint does."""
    return HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "Not implemented yet")
