"""Create the decluttering analyses table

Revision ID: 9b3e6a2d4c17
Revises: 1c4d7854a0b5
Create Date: 2026-10-11 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "9b3e6a2d4c17"
down_revision: str | Sequence[str] | None = "1c4d7854a0b5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "decluttering_analyses",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("groups", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("account_id"),
    )
    # Every table has row-level security with no policy (ADR-0013).
    op.execute("ALTER TABLE decluttering_analyses ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("decluttering_analyses")
