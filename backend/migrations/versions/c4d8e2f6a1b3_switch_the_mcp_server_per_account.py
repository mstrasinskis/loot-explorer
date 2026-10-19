"""Switch the MCP server per account

Revision ID: c4d8e2f6a1b3
Revises: a7c3e9d1f5b2
Create Date: 2026-10-19 22:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c4d8e2f6a1b3"
down_revision: str | Sequence[str] | None = "a7c3e9d1f5b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Off for every account, until its Settings switch it on.
    op.add_column(
        "accounts",
        sa.Column("mcp_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )


def downgrade() -> None:
    op.drop_column("accounts", "mcp_enabled")
