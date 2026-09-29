"""Enable row-level security on every table

Revision ID: bc734ef4bec1
Revises: fa2abcee3f70
Create Date: 2026-09-30 00:49:58.281590
"""

from collections.abc import Sequence

from alembic import op

revision: str = "bc734ef4bec1"
down_revision: str | Sequence[str] | None = "fa2abcee3f70"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Supabase's Data API reads the public schema as roles of its own. With row-level security on and
# no policy, those roles get no row even if a grant reaches them, while the backend, which owns
# the tables, bypasses it. Alembic's own table sits in the schema too.
TABLES = (
    "accounts",
    "items",
    "item_embeddings",
    "knowledge_chunks",
    "usage_records",
    "alembic_version",
)


def upgrade() -> None:
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
