"""Helpers shared by the scanners."""

import logging
from collections import Counter
from collections.abc import Callable, Iterable

from app.scanners.base import Confidence, Finding, ScannerName, Severity, make_fingerprint
from app.scanners.files import TextFile

logger = logging.getLogger(__name__)


class FindingFactory:
    """Builds findings for one file, giving repeated snippets distinct fingerprints."""

    def __init__(self, scanner: ScannerName, file_path: str) -> None:
        self.scanner: ScannerName = scanner
        self.file_path = file_path
        self._seen: Counter[tuple[str, str]] = Counter()

    def make(
        self,
        rule_id: str,
        severity: Severity,
        title: str,
        line: int | None,
        snippet: str,
        remediation: str,
        confidence: Confidence = "medium",
    ) -> Finding:
        self._seen[rule_id, snippet] += 1
        repeat = self._seen[rule_id, snippet]
        identity = snippet if repeat == 1 else f"{snippet} #{repeat}"
        return Finding(
            scanner=self.scanner,
            rule_id=rule_id,
            severity=severity,
            title=title,
            file_path=self.file_path,
            line=line,
            snippet=snippet,
            remediation=remediation,
            confidence=confidence,
            fingerprint=make_fingerprint(self.scanner, rule_id, self.file_path, identity),
        )


def scan_files(
    files: Iterable[TextFile], scan_file: Callable[[TextFile], Iterable[Finding]]
) -> list[Finding]:
    findings: list[Finding] = []
    for file in files:
        try:
            findings.extend(list(scan_file(file)))
        except Exception:
            # One bad file must not hide the rest. The exception is not logged
            # because its message could contain file content.
            logger.warning("a scanner skipped a file: %r", file.path)
    return findings
