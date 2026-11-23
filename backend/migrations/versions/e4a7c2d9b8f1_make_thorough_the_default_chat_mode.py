"""Make thorough the default chat mode of a new account; the accounts that exist keep theirs
(docs/adr/0038-quick-and-thorough-chats.md)

Revision ID: e4a7c2d9b8f1
Revises: 31037ac19fec
Create Date: 2026-11-23 12:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "e4a7c2d9b8f1"
down_revision: str | Sequence[str] | None = "31037ac19fec"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("accounts", schema=None) as batch_op:
        batch_op.alter_column("chat_mode", server_default="thorough")


def downgrade() -> None:
    with op.batch_alter_table("accounts", schema=None) as batch_op:
        batch_op.alter_column("chat_mode", server_default="quick")
