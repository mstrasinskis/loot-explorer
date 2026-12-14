"""Record the background blur's workers, so that one that the system stopped, or that ran when the
whole server stopped, stays as a stop, which says that the instance may have too little memory for
its model (docs/adr/0044-background-blur-by-a-model-in-the-image.md). A downgrade forgets the
stops.

Revision ID: dc9a0e69e791
Revises: 3a21eae0b627
Create Date: 2026-12-14 07:19:20.449174
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "dc9a0e69e791"
down_revision: str | Sequence[str] | None = "3a21eae0b627"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "background_blur_workers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("stopped_at", sa.DateTime(), nullable=True),
        sa.Column("exit_status", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("background_blur_workers")
