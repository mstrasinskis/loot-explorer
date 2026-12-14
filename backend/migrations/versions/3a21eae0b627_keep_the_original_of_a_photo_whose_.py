"""Keep the original of a photo whose background was blurred, beside the blurred photo, until it
is restored (docs/adr/0044-background-blur-by-a-model-in-the-image.md). A downgrade forgets the
originals, and the next start's sweep deletes their files.

Revision ID: 3a21eae0b627
Revises: a97f283c6c72
Create Date: 2026-12-13 23:38:47.732749
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "3a21eae0b627"
down_revision: str | Sequence[str] | None = "a97f283c6c72"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("items", schema=None) as batch_op:
        batch_op.add_column(sa.Column("original_photo_file", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("items", schema=None) as batch_op:
        batch_op.drop_column("original_photo_file")
