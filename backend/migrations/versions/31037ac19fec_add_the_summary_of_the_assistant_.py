"""Add the summary of the assistant conversation, which the older exchanges are folded into as
they leave it (docs/adr/0024-assistant-conversation-on-the-server.md)

Revision ID: 31037ac19fec
Revises: b5d0e3c1a7f2
Create Date: 2026-11-22 22:16:41.119000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "31037ac19fec"
down_revision: str | Sequence[str] | None = "b5d0e3c1a7f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "assistant_summaries",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("text", sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("account_id"),
    )


def downgrade() -> None:
    op.drop_table("assistant_summaries")
