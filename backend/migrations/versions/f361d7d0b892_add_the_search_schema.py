"""Add the search schema

Revision ID: f361d7d0b892
Revises: d3d5e2472b70
Create Date: 2026-09-25 14:32:36.086740
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "f361d7d0b892"
down_revision: str | Sequence[str] | None = "d3d5e2472b70"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ITEM_SEARCH_TSV = (
    "setweight(to_tsvector('english'::regconfig, name), 'A'::\"char\")"
    " || setweight(to_tsvector('english'::regconfig, description || ' '::text"
    " || join_tags(tags)), 'B'::\"char\")"
    " || setweight(to_tsvector('english'::regconfig, COALESCE(long_description, ''::text)"
    " || ' '::text || category || ' '::text || color || ' '::text || material), 'C'::\"char\")"
)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    # A generated column accepts only immutable functions, and array_to_string() is only stable.
    # For text[], it is immutable.
    op.execute(
        "CREATE FUNCTION join_tags(tags text[]) RETURNS text LANGUAGE sql IMMUTABLE"
        " RETURN array_to_string(tags, ' ')"
    )
    op.add_column(
        "items",
        sa.Column(
            "search_tsv",
            postgresql.TSVECTOR(),
            sa.Computed(ITEM_SEARCH_TSV, persisted=True),
            nullable=False,
        ),
    )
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
    op.create_table(
        "knowledge_chunks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(1024), nullable=False),
        sa.Column("content_tsv", postgresql.TSVECTOR(), nullable=False),
        sa.Column("document_path", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("section_path", sa.Text(), nullable=False),
        sa.Column("chunker_version", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("knowledge_chunks")
    op.drop_table("item_embeddings")
    op.drop_column("items", "search_tsv")
    op.execute("DROP FUNCTION join_tags(text[])")
    # The extensions stay, because the upgrade may have found them installed.
