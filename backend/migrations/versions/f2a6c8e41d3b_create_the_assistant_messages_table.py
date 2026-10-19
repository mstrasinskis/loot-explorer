"""Create the assistant messages table

Revision ID: f2a6c8e41d3b
Revises: d4e8f1a2b3c6
Create Date: 2026-10-19 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f2a6c8e41d3b"
down_revision: str | Sequence[str] | None = "d4e8f1a2b3c6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "assistant_messages",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("answer", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("account_id", "id"),
    )
    # Every table has row-level security with no policy (ADR-0013).
    op.execute("ALTER TABLE assistant_messages ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("assistant_messages")
