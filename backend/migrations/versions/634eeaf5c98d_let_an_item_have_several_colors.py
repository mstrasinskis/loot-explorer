"""Let an item have several colors

Revision ID: 634eeaf5c98d
Revises: 7a7c30e77312
Create Date: 2026-10-10 20:05:22.767603
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "634eeaf5c98d"
down_revision: str | Sequence[str] | None = "7a7c30e77312"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("items", sa.Column("colors", sa.ARRAY(sa.Text()), nullable=True))
    op.execute("UPDATE items SET colors = ARRAY[color]")
    op.alter_column("items", "colors", nullable=False)
    op.drop_column("items", "color")


def downgrade() -> None:
    op.add_column("items", sa.Column("color", sa.Text(), nullable=True))
    # Only the dominant color survives.
    op.execute("UPDATE items SET color = colors[1]")
    op.alter_column("items", "color", nullable=False)
    op.drop_column("items", "colors")
