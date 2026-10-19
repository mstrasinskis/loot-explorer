"""Add the kind of a knowledge chunk

Revision ID: a7c3e9d1f5b2
Revises: f2a6c8e41d3b
Create Date: 2026-10-19 21:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7c3e9d1f5b2"
down_revision: str | Sequence[str] | None = "f2a6c8e41d3b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Every chunk stored so far is advice: the help with the app comes with this change, and the
    # ingestion writes the kind of each chunk, so the column needs no default after the fill.
    op.add_column(
        "knowledge_chunks",
        sa.Column("kind", sa.Text(), nullable=False, server_default="advice"),
    )
    op.alter_column("knowledge_chunks", "kind", server_default=None)


def downgrade() -> None:
    op.drop_column("knowledge_chunks", "kind")
