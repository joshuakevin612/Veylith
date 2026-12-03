import pytest

from app.scanners import deps
from app.scanners.deps.osv import Advisory


@pytest.fixture(autouse=True)
def offline_osv(monkeypatch: pytest.MonkeyPatch) -> None:
    """Scanner tests never touch the network: only requests 2.19.0 is 'vulnerable'."""

    def fake(packages):
        advisory = Advisory("GHSA-demo", "Demo problem", "high", "2.20.0")
        return {p: [advisory] for p in packages if (p.name, p.version) == ("requests", "2.19.0")}

    monkeypatch.setattr(deps, "lookup", fake)
