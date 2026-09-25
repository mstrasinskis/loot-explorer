"""The ORM models, one per table. migrations/env.py imports this module, so Alembic sees them all."""

import uuid
from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    ARRAY,
    BigInteger,
    Computed,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

# The dimension of every model in EMBEDDING_MODELS. Another one needs a migration.
EMBEDDING_DIMENSION = 1024

# Written as Postgres prints it back, casts included, so that Alembic sees no difference.
# join_tags() is the migration's immutable array_to_string(), which a generated column needs.
ITEM_SEARCH_TSV = (
    "setweight(to_tsvector('english'::regconfig, name), 'A'::\"char\")"
    " || setweight(to_tsvector('english'::regconfig, description || ' '::text"
    " || join_tags(tags)), 'B'::\"char\")"
    " || setweight(to_tsvector('english'::regconfig, COALESCE(long_description, ''::text)"
    " || ' '::text || category || ' '::text || color || ' '::text || material), 'C'::\"char\")"
)


class Account(Base):
    """An account. It has no personal data, and its token is stored only as a SHA-256 digest."""

    __tablename__ = "accounts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Item(Base):
    """An item of an account's catalog. The columns are the fields of the API's `Item`.

    The client generates the ID, so it is unique only within the account. The times are Unix
    milliseconds, and the JSON columns hold the API's JSON, camelCase keys included.
    """

    __tablename__ = "items"

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    creation_time: Mapped[int] = mapped_column(BigInteger)
    last_edited_time: Mapped[int] = mapped_column(BigInteger)
    name: Mapped[str]
    description: Mapped[str]
    long_description: Mapped[str | None]
    size: Mapped[str]
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text))
    color: Mapped[str]
    material: Mapped[str]
    category: Mapped[str]
    orientation: Mapped[str]
    # -1 means unknown.
    purchase_date: Mapped[int] = mapped_column(BigInteger)
    purchase_date_input: Mapped[str]
    purchase_price: Mapped[float]
    annual_upkeep: Mapped[float]
    annual_usage_frequency: Mapped[float]
    usage_frequency_input: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # The container's item ID, or '' for none. No foreign key, as in the frontend.
    stored_in: Mapped[str]
    is_container: Mapped[bool]
    is_present: Mapped[bool]
    weight: Mapped[float]
    volume_estimate: Mapped[dict[str, Any]] = mapped_column(JSONB)
    detected: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # The JPEG thumbnail, and the photo's file name in the account's photo directory, with its
    # MIME type. An item without a photo has none of them.
    thumbnail: Mapped[bytes | None]
    photo_file: Mapped[str | None]
    photo_type: Mapped[str | None]
    # The full text of catalog search. Postgres writes it, and the item API never loads it.
    search_tsv: Mapped[str] = mapped_column(
        TSVECTOR, Computed(ITEM_SEARCH_TSV, persisted=True), deferred=True
    )


class ItemEmbedding(Base):
    """An item's embedding for catalog search and the duplicate check, with what it was made from.

    The foreign key includes the account, so an entry never points into another account.
    """

    __tablename__ = "item_embeddings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["account_id", "item_id"], ["items.account_id", "items.id"], ondelete="CASCADE"
        ),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    item_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSION))
    model: Mapped[str]
    template_version: Mapped[int]
    # SHA-256 of the embedded text
    text_hash: Mapped[bytes]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class KnowledgeChunk(Base):
    """A chunk of the knowledge-base library, shared by all accounts.

    The layout is the one that langchain-postgres's PGVectorStore reads and writes.
    """

    __tablename__ = "knowledge_chunks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    content: Mapped[str]
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSION))
    # PGVectorStore writes it on insert, so it cannot be a generated column.
    content_tsv: Mapped[str] = mapped_column(TSVECTOR)
    # Relative to backend/knowledge/
    document_path: Mapped[str]
    title: Mapped[str]
    # The headers, joined with " > "
    section_path: Mapped[str]
    chunker_version: Mapped[str]


class UsageRecord(Base):
    """What the provider billed for one request of an account, failed requests included."""

    __tablename__ = "usage_records"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # A UsageKind from app/usage/service.py
    kind: Mapped[str]
    model: Mapped[str]
    prompt_tokens: Mapped[int]
    completion_tokens: Mapped[int]
    total_tokens: Mapped[int]
    cost_cents: Mapped[float]
    # Set when the billed request failed
    error_code: Mapped[str | None]
