"""Guards CONTRACT 2: openapi.json is fresh and has what the dashboard needs."""

import json
from pathlib import Path

from app.main import app

OPENAPI = Path(__file__).resolve().parents[2] / "openapi.json"


def test_openapi_json_is_fresh() -> None:
    committed = json.loads(OPENAPI.read_text(encoding="utf-8"))
    assert committed == app.openapi(), "run: uv run python scripts/export_openapi.py"


def test_dashboard_endpoints_exist() -> None:
    paths = app.openapi()["paths"]
    for path, method in [
        ("/api/me", "get"),
        ("/api/repos", "get"),
        ("/api/repos/{repo_id}", "get"),
        ("/api/repos/{repo_id}/scans", "get"),
        ("/api/repos/{repo_id}/scan", "post"),
        ("/api/repos/{repo_id}/findings", "get"),
        ("/api/repos/{repo_id}/trends", "get"),
        ("/api/dashboard/summary", "get"),
        ("/api/repos/{repo_id}", "patch"),
        ("/api/repos/{repo_id}/branches", "get"),
        ("/api/repos/{repo_id}/scan-all", "post"),
        ("/api/repos/{repo_id}/triage", "put"),
        ("/api/repos/{repo_id}/triage", "delete"),
        ("/api/me", "delete"),
        ("/api/me/github-token", "put"),
        ("/api/me/github-token", "delete"),
        ("/api/repos/{repo_id}", "delete"),
    ]:
        assert method in paths.get(path, {}), f"{method.upper()} {path} missing"


def test_counts_fields_are_required() -> None:
    counts = app.openapi()["components"]["schemas"]["Counts"]
    assert set(counts["required"]) == {"critical", "high", "medium", "low"}
