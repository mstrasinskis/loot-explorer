"""Add the items of a decluttering analysis

Revision ID: 7b961f4d7896
Revises: e5a9c3d7b1f4
Create Date: 2026-10-11 18:40:25.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "7b961f4d7896"
down_revision: str | Sequence[str] | None = "e5a9c3d7b1f4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The IDs of the items the run looked at, when the request chose them; NULL for the whole
    # catalog
    op.add_column(
        "decluttering_analyses",
        sa.Column("item_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("decluttering_analyses", "item_ids")
