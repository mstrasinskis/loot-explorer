"""Drop the detected column

Revision ID: a1227d7735c9
Revises: f361d7d0b892
Create Date: 2026-09-27 14:48:34.556684
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a1227d7735c9"
down_revision: str | Sequence[str] | None = "f361d7d0b892"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("items", "detected")


def downgrade() -> None:
    # The snapshot's contents are gone. The default lets the column come back on a
    # table that has rows.
    op.add_column(
        "items",
        sa.Column(
            "detected",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
