"""Create the decluttering sessions table

Revision ID: e5a9c3d7b1f4
Revises: c7d2e9f04a1b
Create Date: 2026-10-12 09:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e5a9c3d7b1f4"
down_revision: str | Sequence[str] | None = "c7d2e9f04a1b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "decluttering_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("group", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("messages", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_decluttering_sessions_account_id"),
        "decluttering_sessions",
        ["account_id"],
        unique=False,
    )
    # Every table has row-level security with no policy (ADR-0013).
    op.execute("ALTER TABLE decluttering_sessions ENABLE ROW LEVEL SECURITY")
    # The session that started a trial, kept until the session is deleted
    op.add_column("trials", sa.Column("session_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "trials_session_id_fkey",
        "trials",
        "decluttering_sessions",
        ["session_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("trials_session_id_fkey", "trials", type_="foreignkey")
    op.drop_column("trials", "session_id")
    op.drop_index(op.f("ix_decluttering_sessions_account_id"), table_name="decluttering_sessions")
    op.drop_table("decluttering_sessions")
