"""Move the vectors into the item

Revision ID: 8e1d5b7c2a90
Revises: f7f24519a6d1
Create Date: 2026-10-25 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision: str = "8e1d5b7c2a90"
down_revision: str | Sequence[str] | None = "f7f24519a6d1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The vectors are sealed now (ADR-0028), and the server cannot seal the ones that exist
    # without the tokens: the items go without vectors until the backfill or their next save.
    op.add_column("items", sa.Column("vectors", sa.LargeBinary(), nullable=True))
    op.add_column("items", sa.Column("embedding_model", sa.Text(), nullable=True))
    op.drop_table("item_embeddings")
    op.drop_column("item_functions", "embedding")
    op.drop_column("item_functions", "embedding_model")


def downgrade() -> None:
    op.add_column("item_functions", sa.Column("embedding_model", sa.Text(), nullable=True))
    op.add_column("item_functions", sa.Column("embedding", Vector(1024), nullable=True))
    op.create_table(
        "item_embeddings",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("embedding", Vector(1024), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("template_version", sa.Integer(), nullable=False),
        sa.Column("text_hash", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["account_id", "item_id"], ["items.account_id", "items.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("account_id", "item_id"),
    )
    # Every table has row-level security with no policy (ADR-0013).
    op.execute("ALTER TABLE item_embeddings ENABLE ROW LEVEL SECURITY")
    op.drop_column("items", "embedding_model")
    op.drop_column("items", "vectors")
