"""Drop the present column

Revision ID: a6d63f1cf7e1
Revises: e2fd72e49fee
Create Date: 2026-09-27 15:08:51.206310
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a6d63f1cf7e1"
down_revision: str | Sequence[str] | None = "e2fd72e49fee"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("items", "is_present")


def downgrade() -> None:
    # A present is an item with a price of 0 now, so no item gets the flag back. The default
    # lets the column come back on a table that has rows.
    op.add_column(
        "items",
        sa.Column("is_present", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
