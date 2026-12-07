"""users.personal_token

Revision ID: d7a1c9e4f2b6
Revises: b5d2e8f1a3c4
Create Date: 2026-12-07 16:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d7a1c9e4f2b6"
down_revision: str | Sequence[str] | None = "b5d2e8f1a3c4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("personal_token", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "personal_token")
