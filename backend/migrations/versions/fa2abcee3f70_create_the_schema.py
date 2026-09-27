"""Create the schema

Revision ID: fa2abcee3f70
Revises:
Create Date: 2026-09-27 17:05:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "fa2abcee3f70"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ITEM_SEARCH_TSV = (
    "setweight(to_tsvector('english'::regconfig, name), 'A'::\"char\")"
    " || setweight(to_tsvector('english'::regconfig, description || ' '::text"
    " || join_tags(tags)), 'B'::\"char\")"
    " || setweight(to_tsvector('english'::regconfig, category || ' '::text || color"
    " || ' '::text || material), 'C'::\"char\")"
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
    op.create_table(
        "accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_table(
        "items",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("creation_time", sa.BigInteger(), nullable=False),
        sa.Column("last_edited_time", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("size", sa.Text(), nullable=False),
        sa.Column("tags", sa.ARRAY(sa.Text()), nullable=False),
        sa.Column("color", sa.Text(), nullable=False),
        sa.Column("material", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("purchase_date", sa.BigInteger(), nullable=False),
        sa.Column("purchase_date_input", sa.Text(), nullable=False),
        sa.Column("purchase_price", sa.Double(), nullable=False),
        sa.Column("annual_upkeep", sa.Double(), nullable=False),
        sa.Column("annual_usage_frequency", sa.Double(), nullable=False),
        sa.Column("stored_in", sa.Text(), nullable=False),
        sa.Column("is_container", sa.Boolean(), nullable=False),
        sa.Column("weight", sa.Double(), nullable=False),
        sa.Column("volume_estimate", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("thumbnail", sa.LargeBinary(), nullable=True),
        sa.Column("photo_file", sa.Text(), nullable=True),
        sa.Column("photo_type", sa.Text(), nullable=True),
        sa.Column(
            "search_tsv",
            postgresql.TSVECTOR(),
            sa.Computed(ITEM_SEARCH_TSV, persisted=True),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("account_id", "id"),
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
    op.create_table(
        "usage_records",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False),
        sa.Column("completion_tokens", sa.Integer(), nullable=False),
        sa.Column("total_tokens", sa.Integer(), nullable=False),
        sa.Column("cost_cents", sa.Double(), nullable=False),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_usage_records_account_id"), "usage_records", ["account_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_usage_records_account_id"), table_name="usage_records")
    op.drop_table("usage_records")
    op.drop_table("knowledge_chunks")
    op.drop_table("item_embeddings")
    op.drop_table("items")
    op.drop_table("accounts")
    op.execute("DROP FUNCTION join_tags(text[])")
    # The extensions stay, because the upgrade may have found them installed.
