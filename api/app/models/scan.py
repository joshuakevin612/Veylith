from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

SCAN_STATUSES = ("queued", "running", "done", "failed")
SCAN_TRIGGERS = ("push", "manual", "initial")


class Scan(Base):
    """One scan of one commit. Rows with status "queued" are the job queue."""

    __tablename__ = "scans"

    id: Mapped[int] = mapped_column(primary_key=True)
    repository_id: Mapped[int] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"), index=True
    )
    commit_sha: Mapped[str] = mapped_column(String(40))
    branch: Mapped[str] = mapped_column(String(255))
    trigger: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10), default="queued", server_default="queued")
    score: Mapped[int | None] = mapped_column(Integer)
    critical: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    high: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    medium: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    low: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Short, safe message only: never file content or a secret.
    error: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint(f"status IN {SCAN_STATUSES}", name="status"),
        CheckConstraint(f"trigger IN {SCAN_TRIGGERS}", name="trigger"),
        # The worker claims the oldest queued scan with SELECT ... FOR UPDATE SKIP LOCKED.
        Index("ix_scans_queued", "created_at", postgresql_where="status = 'queued'"),
    )
