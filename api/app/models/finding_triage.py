from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

TRIAGE_STATUSES = ("ignored", "false_positive")


class FindingTriage(Base):
    """A user's decision about one problem in one repository.

    Keyed on the fingerprint, not the finding row, so it survives rescans and covers
    every branch.
    """

    __tablename__ = "finding_triage"

    id: Mapped[int] = mapped_column(primary_key=True)
    repository_id: Mapped[int] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"), index=True
    )
    fingerprint: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("repository_id", "fingerprint"),
        CheckConstraint(f"status IN {TRIAGE_STATUSES}", name="status"),
    )
