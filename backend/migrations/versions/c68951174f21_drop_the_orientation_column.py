"""Drop the orientation column

Revision ID: c68951174f21
Revises: a1227d7735c9
Create Date: 2026-09-27 14:56:52.159505
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c68951174f21"
down_revision: str | Sequence[str] | None = "a1227d7735c9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("items", "orientation")


def downgrade() -> None:
    # The values are gone. The default, the one unknown values got, lets the column come back
    # on a table that has rows.
    op.add_column(
        "items", sa.Column("orientation", sa.Text(), nullable=False, server_default="neutral")
    )
