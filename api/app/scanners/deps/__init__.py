"""Dependency scanner: our own lockfile parsers, OSV.dev as the vulnerability database."""

from collections.abc import Callable, Iterable
from pathlib import Path

from app.scanners.base import Finding, ScannerName
from app.scanners.common import FindingFactory
from app.scanners.deps.osv import Advisory, lookup
from app.scanners.deps.parsers import Package, collect_packages


class DepsScanner:
    name: ScannerName = "deps"

    def __init__(
        self, lookup_fn: Callable[[Iterable[Package]], dict[Package, list[Advisory]]] | None = None
    ) -> None:
        self._lookup = lookup_fn

    def scan(self, repo_dir: Path) -> list[Finding]:
        found = collect_packages(repo_dir)
        if not found:
            return []
        # An OSV failure is raised on purpose: returning nothing would make every
        # known vulnerability look fixed.
        advisories = (self._lookup or lookup)({entry.package for entry in found})
        findings: list[Finding] = []
        factories: dict[str, FindingFactory] = {}
        for entry in found:
            factory = factories.setdefault(entry.file_path, FindingFactory("deps", entry.file_path))
            name, version = entry.package.name, entry.package.version
            for advisory in advisories.get(entry.package, []):
                if advisory.fixed:
                    remediation = f"Upgrade {name} from {version} to {advisory.fixed} or later."
                else:
                    remediation = f"No fixed version of {name} is listed. Check {advisory.id}."
                findings.append(
                    factory.make(
                        advisory.id,
                        advisory.severity,
                        f"{name} {version}: {advisory.summary}"[:200],
                        entry.line,
                        f"{name}@{version}",
                        remediation,
                        "high",
                    )
                )
        return findings
