"""Keep the vectors in two columns

Revision ID: 08f200011dec
Revises: 8e1d5b7c2a90
Create Date: 2026-10-25 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "08f200011dec"
down_revision: str | Sequence[str] | None = "8e1d5b7c2a90"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The item's embedding and its functions' go into a column each, as 8-bit integers. The server
    # cannot convert the sealed vectors without the tokens: the items go without vectors until the
    # backfill or their next save.
    op.add_column("items", sa.Column("embedding", sa.LargeBinary(), nullable=True))
    op.add_column("items", sa.Column("function_embeddings", sa.LargeBinary(), nullable=True))
    op.drop_column("items", "vectors")
    op.execute("UPDATE items SET embedding_model = NULL")


def downgrade() -> None:
    op.add_column("items", sa.Column("vectors", sa.LargeBinary(), nullable=True))
    op.drop_column("items", "function_embeddings")
    op.drop_column("items", "embedding")
    op.execute("UPDATE items SET embedding_model = NULL")
