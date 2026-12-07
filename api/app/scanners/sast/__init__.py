"""Static analysis: Python through the ast module, JavaScript/TypeScript through regex rules.

Scanned code is parsed as text and never executed or imported.
"""

import re
from collections.abc import Iterator
from pathlib import Path

from app.scanners.base import Finding, ScannerName
from app.scanners.common import FindingFactory, scan_files
from app.scanners.files import LINE_BREAK, TextFile, iter_text_files
from app.scanners.sast.javascript import JS_SUFFIXES, find_javascript
from app.scanners.sast.python import find_python
from app.scanners.secrets import redact_line

# Findings here are usually deliberate or never shipped.
_TEST_PATH = re.compile(
    r"(?:^|/)(?:tests?|__tests__|spec|examples?|fixtures)/"
    r"|(?:^|/)(?:test_[^/]*\.py|conftest\.py|[^/]*_test\.py|[^/]*\.(?:test|spec)\.[cm]?[jt]sx?)$",
    re.IGNORECASE,
)


class SastScanner:
    name: ScannerName = "sast"

    def scan(self, repo_dir: Path) -> list[Finding]:
        return scan_files(iter_text_files(repo_dir), self._scan_file)

    def _scan_file(self, file: TextFile) -> Iterator[Finding]:
        name = file.name.lower()
        if name.endswith(".py"):
            hits = find_python(file.text)
        elif name.endswith(JS_SUFFIXES):
            hits = find_javascript(file.text)
        else:
            return
        factory = FindingFactory("sast", file.path)
        lines = LINE_BREAK.split(file.text)
        confidence = "low" if _TEST_PATH.search(file.path) else "medium"
        for rule, number in hits:
            yield factory.make(
                rule.rule_id,
                rule.severity,
                rule.title,
                number,
                redact_line(lines[number - 1]),
                rule.remediation,
                confidence,
            )
