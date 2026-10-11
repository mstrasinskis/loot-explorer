"""Create the trials table

Revision ID: c7d2e9f04a1b
Revises: 9b3e6a2d4c17
Create Date: 2026-10-11 21:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c7d2e9f04a1b"
down_revision: str | Sequence[str] | None = "9b3e6a2d4c17"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "trials",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("substitutes", sa.Text(), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["account_id", "item_id"], ["items.account_id", "items.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    # One active trial per item
    op.create_index(
        "ix_trials_active_item",
        "trials",
        ["account_id", "item_id"],
        unique=True,
        postgresql_where=sa.text("ended_at IS NULL"),
    )
    # Every table has row-level security with no policy (ADR-0013).
    op.execute("ALTER TABLE trials ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index("ix_trials_active_item", table_name="trials")
    op.drop_table("trials")
