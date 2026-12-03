from dataclasses import dataclass

from app.scanners.base import Severity


@dataclass(frozen=True)
class SastRule:
    rule_id: str
    severity: Severity
    title: str
    remediation: str
