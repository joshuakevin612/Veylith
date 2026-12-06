from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import get_settings
from app.routers import auth, dashboard, github, health, repos, scans, webhooks


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Start the scan worker inside the API process when RUN_WORKER=1."""
    stop = None
    if get_settings().run_worker:
        from app.worker import start_in_background

        stop = start_in_background()
    yield
    if stop is not None:
        stop.set()


app = FastAPI(title="Veylith API", version="0.1.0", lifespan=lifespan)

# Every router is mounted under /api so the Next.js rewrite can forward /api/* here.
# Add one line per router; keep them alphabetical to avoid merge conflicts.
app.include_router(auth.router, prefix="/api")
app.include_router(dashboard.router, prefix="/api")
app.include_router(github.router, prefix="/api")
app.include_router(health.router, prefix="/api")
app.include_router(repos.router, prefix="/api")
app.include_router(scans.router, prefix="/api")
app.include_router(webhooks.router, prefix="/api")
