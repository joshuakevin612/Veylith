"""Query OSV.dev. Only package names and versions are ever sent."""

import math
import re
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from urllib.parse import quote

import httpx

from app.scanners.base import Severity
from app.scanners.deps.parsers import Package, normalise_pypi

API = "https://api.osv.dev/v1"
BATCH_SIZE = 1000
MAX_PACKAGES = 5000
MAX_ADVISORIES = 1000


@dataclass(frozen=True)
class Advisory:
    id: str
    summary: str
    severity: Severity
    fixed: str | None


_WEIGHTS = {
    "AV": {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2},
    "AC": {"L": 0.77, "H": 0.44},
    "UI": {"N": 0.85, "R": 0.62},
    "C": {"H": 0.56, "L": 0.22, "N": 0.0},
}


def cvss3_score(vector: str) -> float | None:
    """CVSS 3.x base score, following the published formula."""
    try:
        m = dict(part.split(":", 1) for part in vector.split("/")[1:])
        changed = m["S"] == "C"
        privileges = {"N": 0.85, "L": 0.68 if changed else 0.62, "H": 0.5 if changed else 0.27}
        impacts = [_WEIGHTS["C"][m[k]] for k in ("C", "I", "A")]
        iss = 1 - math.prod(1 - i for i in impacts)
        if changed:
            impact = 7.52 * (iss - 0.029) - 3.25 * (iss - 0.02) ** 15
        else:
            impact = 6.42 * iss
        if impact <= 0:
            return 0.0
        reach = 8.22 * _WEIGHTS["AV"][m["AV"]] * _WEIGHTS["AC"][m["AC"]]
        reach *= privileges[m["PR"]] * _WEIGHTS["UI"][m["UI"]]
        total = min((impact + reach) * (1.08 if changed else 1), 10)
        return math.ceil(round(total * 100000) / 10000) / 10
    except (KeyError, ValueError):
        return None


def severity_of(vuln: dict) -> Severity:
    for item in vuln.get("severity", []):
        if item.get("type") == "CVSS_V3":
            score = cvss3_score(item.get("score", ""))
            if score is not None:
                if score >= 9:
                    return "critical"
                if score >= 7:
                    return "high"
                return "medium" if score >= 4 else "low"
    label = str(vuln.get("database_specific", {}).get("severity", "")).upper()
    named: dict[str, Severity] = {"CRITICAL": "critical", "HIGH": "high", "LOW": "low"}
    return named.get(label, "medium")


def _version_key(version: str) -> tuple:
    """Sort key. Build metadata is ignored, so Go's "2.0.0+incompatible" equals "2.0.0"; a
    pre-release such as Go's "1.2.4-0.2021..." sorts before its release "1.2.4"."""
    core, _, _ = version.partition("+")
    release, dash, pre = core.partition("-")
    parts = tuple((0, int(p), "") if p.isdecimal() else (1, 0, p) for p in re.split(r"[.-]", pre))
    return tuple(int(n) for n in re.findall(r"\d+", release)), 0 if dash else 1, parts


def fixed_version(vuln: dict, package: Package) -> str | None:
    """The smallest listed fix that is newer than the installed version."""
    candidates = []
    for affected in vuln.get("affected", []):
        name = affected.get("package", {}).get("name", "")
        if package.ecosystem == "PyPI":
            name = normalise_pypi(name)
        if name != package.name:
            continue
        for span in affected.get("ranges", []):
            if span.get("type") == "GIT":
                continue
            candidates += [e["fixed"] for e in span.get("events", []) if "fixed" in e]
    newer = [v for v in candidates if _version_key(v) > _version_key(package.version)]
    return min(newer, key=_version_key, default=None)


def _unique(vulns: list[dict]) -> list[dict]:
    """OSV often lists one problem under several ids; keep one, preferring GHSA."""
    seen: set[str] = set()
    kept = []
    for vuln in sorted(vulns, key=lambda v: (not v["id"].startswith("GHSA"), v["id"])):
        ids = {vuln["id"], *vuln.get("aliases", [])}
        if not ids & seen and not vuln.get("withdrawn"):
            kept.append(vuln)
        seen |= ids
    return kept


def lookup(
    packages: Iterable[Package], client: httpx.Client | None = None
) -> dict[Package, list[Advisory]]:
    ordered = sorted(packages, key=lambda p: (p.ecosystem, p.name, p.version))[:MAX_PACKAGES]
    own_client = client is None
    client = client or httpx.Client(timeout=20)
    try:
        ids: dict[Package, list[str]] = {}
        for start in range(0, len(ordered), BATCH_SIZE):
            batch = ordered[start : start + BATCH_SIZE]
            queries = [
                {"package": {"ecosystem": p.ecosystem, "name": p.name}, "version": p.version}
                for p in batch
            ]
            response = client.post(f"{API}/querybatch", json={"queries": queries})
            response.raise_for_status()
            for package, result in zip(batch, response.json()["results"], strict=True):
                if vulns := result.get("vulns"):
                    ids[package] = [v["id"] for v in vulns]

        def detail(vuln_id: str) -> dict:
            response = client.get(f"{API}/vulns/{quote(vuln_id, safe='')}")
            response.raise_for_status()
            return response.json()

        wanted = sorted({i for found in ids.values() for i in found})[:MAX_ADVISORIES]
        with ThreadPoolExecutor(max_workers=8) as pool:
            details = dict(zip(wanted, pool.map(detail, wanted), strict=True))
    finally:
        if own_client:
            client.close()

    return {
        package: [
            Advisory(
                v["id"],
                v.get("summary") or "Known vulnerability",
                severity_of(v),
                fixed_version(v, package),
            )
            for v in _unique([details[i] for i in found if i in details])
        ]
        for package, found in ids.items()
    }
