"""Model sanity checks that need no database."""

from app.db import Base
from app.models import Finding, Repository, Scan


def test_all_tables_registered() -> None:
    assert set(Base.metadata.tables) == {
        "users",
        "repositories",
        "scans",
        "findings",
        "finding_triage",
        "webhook_deliveries",
    }


def test_rows_cascade_from_user_down() -> None:
    for table, column in [
        (Repository.__table__, "user_id"),
        (Scan.__table__, "repository_id"),
        (Finding.__table__, "scan_id"),
    ]:
        (fk,) = table.c[column].foreign_keys
        assert fk.ondelete == "CASCADE"
