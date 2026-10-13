"""Create the Wannabuy sessions table

Revision ID: 3d8f2b6a9c41
Revises: 4f1c9a7b2e63
Create Date: 2026-10-13 09:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "3d8f2b6a9c41"
down_revision: str | Sequence[str] | None = "4f1c9a7b2e63"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "wannabuy_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=True),
        sa.Column("thing", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("thumbnail", sa.LargeBinary(), nullable=True),
        sa.Column("similar_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("messages", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_wannabuy_sessions_account_id"), "wannabuy_sessions", ["account_id"], unique=False
    )
    # Every table has row-level security with no policy (ADR-0013).
    op.execute("ALTER TABLE wannabuy_sessions ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index(op.f("ix_wannabuy_sessions_account_id"), table_name="wannabuy_sessions")
    op.drop_table("wannabuy_sessions")
