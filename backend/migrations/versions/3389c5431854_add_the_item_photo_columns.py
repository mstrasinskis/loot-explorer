"""Add the item photo columns

Revision ID: 3389c5431854
Revises: aa9cecc9b8eb
Create Date: 2026-09-24 22:51:16.864366
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "3389c5431854"
down_revision: str | Sequence[str] | None = "aa9cecc9b8eb"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("items", sa.Column("thumbnail", sa.LargeBinary(), nullable=True))
    op.add_column("items", sa.Column("photo_file", sa.Text(), nullable=True))
    op.add_column("items", sa.Column("photo_type", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("items", "photo_type")
    op.drop_column("items", "photo_file")
    op.drop_column("items", "thumbnail")
