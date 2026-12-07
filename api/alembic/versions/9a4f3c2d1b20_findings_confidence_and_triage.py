"""findings.confidence and finding_triage

Revision ID: 9a4f3c2d1b20
Revises: 7c1e2a9b4d10
Create Date: 2026-12-07 14:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "9a4f3c2d1b20"
down_revision: str | Sequence[str] | None = "7c1e2a9b4d10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "findings",
        sa.Column("confidence", sa.String(length=10), server_default="medium", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_findings_confidence"), "findings", "confidence IN ('high', 'medium', 'low')"
    )
    op.create_table(
        "finding_triage",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("repository_id", sa.Integer(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('ignored', 'false_positive')", name=op.f("ck_finding_triage_status")
        ),
        sa.ForeignKeyConstraint(
            ["repository_id"],
            ["repositories.id"],
            name=op.f("fk_finding_triage_repository_id_repositories"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finding_triage")),
        sa.UniqueConstraint(
            "repository_id", "fingerprint", name=op.f("uq_finding_triage_repository_id")
        ),
    )
    op.create_index(
        op.f("ix_finding_triage_repository_id"), "finding_triage", ["repository_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_finding_triage_repository_id"), table_name="finding_triage")
    op.drop_table("finding_triage")
    op.drop_constraint(op.f("ck_findings_confidence"), "findings", type_="check")
    op.drop_column("findings", "confidence")
