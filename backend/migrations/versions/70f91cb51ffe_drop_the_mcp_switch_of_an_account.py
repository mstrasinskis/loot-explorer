"""Drop the MCP switch of an account

Revision ID: 70f91cb51ffe
Revises: 1bec2b6895c3
Create Date: 2026-10-25 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "70f91cb51ffe"
down_revision: str | Sequence[str] | None = "1bec2b6895c3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("accounts", "mcp_enabled")


def downgrade() -> None:
    op.add_column(
        "accounts",
        sa.Column("mcp_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
