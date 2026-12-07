"""repositories.scan_all_branches

Revision ID: 7c1e2a9b4d10
Revises: 053de99a3988
Create Date: 2026-12-07 13:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "7c1e2a9b4d10"
down_revision: str | Sequence[str] | None = "053de99a3988"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "repositories",
        sa.Column("scan_all_branches", sa.Boolean(), server_default="false", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("repositories", "scan_all_branches")
