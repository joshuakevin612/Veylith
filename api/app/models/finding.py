from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

SEVERITIES = ("critical", "high", "medium", "low")
SCANNERS = ("secrets", "deps", "sast")
FINDING_STATES = ("new", "existing", "fixed")
CONFIDENCES = ("high", "medium", "low")


class Finding(Base):
    """A finding of one scan. "fixed" rows are copied from the previous scan for the diff."""

    __tablename__ = "findings"

    id: Mapped[int] = mapped_column(primary_key=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id", ondelete="CASCADE"), index=True)
    repository_id: Mapped[int] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"), index=True
    )
    scanner: Mapped[str] = mapped_column(String(10))
    rule_id: Mapped[str] = mapped_column(String(200))
    severity: Mapped[str] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(Text)
    file_path: Mapped[str] = mapped_column(Text)
    line: Mapped[int | None] = mapped_column(Integer)
    # Already redacted by the scanner. Never store a raw secret.
    snippet: Mapped[str] = mapped_column(Text)
    remediation: Mapped[str] = mapped_column(Text)
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    state: Mapped[str] = mapped_column(String(10))
    # How sure the rule is. Scanners that do not set it yet get the database default.
    confidence: Mapped[str] = mapped_column(String(10), default="medium", server_default="medium")

    __table_args__ = (
        CheckConstraint(f"confidence IN {CONFIDENCES}", name="confidence"),
        CheckConstraint(f"scanner IN {SCANNERS}", name="scanner"),
        CheckConstraint(f"severity IN {SEVERITIES}", name="severity"),
        CheckConstraint(f"state IN {FINDING_STATES}", name="state"),
    )
