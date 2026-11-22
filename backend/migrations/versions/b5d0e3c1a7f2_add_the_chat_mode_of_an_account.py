"""Add the chat mode of an account, quick or thorough, which picks the model of its assistant and
its Before you buy sessions (docs/adr/0038-quick-and-thorough-chats.md)

Revision ID: b5d0e3c1a7f2
Revises: 7068bc567fe7
Create Date: 2026-11-22 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b5d0e3c1a7f2"
down_revision: str | Sequence[str] | None = "7068bc567fe7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("accounts", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("chat_mode", sa.Text(), server_default="quick", nullable=False)
        )


def downgrade() -> None:
    with op.batch_alter_table("accounts", schema=None) as batch_op:
        batch_op.drop_column("chat_mode")
