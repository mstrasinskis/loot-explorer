"""Add the accounts table

Revision ID: 26c5948336b4
Revises:
Create Date: 2026-09-24 21:41:04.309608
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "26c5948336b4"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )


def downgrade() -> None:
    op.drop_table("accounts")
