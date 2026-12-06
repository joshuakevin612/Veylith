from fastapi import APIRouter, Response
from pydantic import BaseModel

router = APIRouter(tags=["health"])


class Health(BaseModel):
    status: str


@router.get("/health", response_model=Health)
def health() -> Health:
    """Used by the uptime pinger and by the web app's hello-world check."""
    return Health(status="ok")


@router.head("/health", include_in_schema=False)
def health_head() -> Response:
    """Free uptime monitors (e.g. UptimeRobot) send HEAD and treat 405 as down."""
    return Response(status_code=200)
