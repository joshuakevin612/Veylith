from fastapi import FastAPI

from app.routers import auth, dashboard, github, health, repos, scans, webhooks

app = FastAPI(title="Veylith API", version="0.1.0")

# Every router is mounted under /api so the Next.js rewrite can forward /api/* here.
# Add one line per router; keep them alphabetical to avoid merge conflicts.
app.include_router(auth.router, prefix="/api")
app.include_router(dashboard.router, prefix="/api")
app.include_router(github.router, prefix="/api")
app.include_router(health.router, prefix="/api")
app.include_router(repos.router, prefix="/api")
app.include_router(scans.router, prefix="/api")
app.include_router(webhooks.router, prefix="/api")
