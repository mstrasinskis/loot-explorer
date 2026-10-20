"""Create the photo deletions table

Revision ID: 1bec2b6895c3
Revises: c4d8e2f6a1b3
Create Date: 2026-10-20 20:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "1bec2b6895c3"
down_revision: str | Sequence[str] | None = "c4d8e2f6a1b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # No foreign key: a row outlives its account, whose photos it still has to delete.
    op.create_table(
        "photo_deletions",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("photo_file", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    # Every table has row-level security with no policy (ADR-0013).
    op.execute("ALTER TABLE photo_deletions ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("photo_deletions")
