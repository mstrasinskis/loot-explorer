"""Add the usage of a decluttering analysis

Revision ID: 2b832aa55cdf
Revises: 8a90f6b07014
Create Date: 2026-10-13 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "2b832aa55cdf"
down_revision: str | Sequence[str] | None = "8a90f6b07014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # What the run billed; NULL when the provider reported none, or when no call was made
    op.add_column(
        "decluttering_analyses",
        sa.Column("usage", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("decluttering_analyses", "usage")
