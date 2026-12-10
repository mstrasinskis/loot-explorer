"""Drop the queue of photo deletions: a photo is deleted after the commit that lets go of it, and
the sweep at each start deletes what a failure left (app/catalog/photo_sweep.py)

The queue's rows go with it. The files they named are photos that no row names, which the sweep
deletes at the first start of this version.

Revision ID: e9baa78c0c9b
Revises: 8e2b6d4f1a93
Create Date: 2026-12-10 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e9baa78c0c9b"
down_revision: str | Sequence[str] | None = "8e2b6d4f1a93"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_table("photo_deletions")


def downgrade() -> None:
    op.create_table(
        "photo_deletions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("photo_file", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sqlite_autoincrement=True,
    )
