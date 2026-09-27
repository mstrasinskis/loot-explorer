"""Drop the usage frequency input column

Revision ID: e2fd72e49fee
Revises: c68951174f21
Create Date: 2026-09-27 15:00:55.844868
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e2fd72e49fee"
down_revision: str | Sequence[str] | None = "c68951174f21"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("items", "usage_frequency_input")


def downgrade() -> None:
    # The months are gone. The stable mode fits any annualUsageFrequency, and the default
    # lets the column come back on a table that has rows.
    op.add_column(
        "items",
        sa.Column(
            "usage_frequency_input",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("""'{"mode": "stable"}'::jsonb"""),
        ),
    )
