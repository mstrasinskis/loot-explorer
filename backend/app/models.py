"""The ORM models, one per table. migrations/env.py imports this module, so Alembic sees them all."""

import uuid
from datetime import date, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

# The dimension of EMBEDDING_MODEL's vectors. A model of another dimension needs a migration.
EMBEDDING_DIMENSION = 1024


class Account(Base):
    """An account. It has no personal data, and its token is stored only as a SHA-256 digest."""

    __tablename__ = "accounts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    # The account key, which seals the account's data, sealed by a key that only the token
    # derives (app/crypto.py, ADR-0028)
    wrapped_key: Mapped[bytes]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # The number of the item created last, from which `save_item()` counts on. A number is never
    # reused, so a deleted item's number stays free.
    last_item_number: Mapped[int] = mapped_column(default=0, server_default="0")
    # Whether the MCP server (app/mcp) serves the account's catalog. Off until Settings switches
    # it on.
    mcp_enabled: Mapped[bool] = mapped_column(default=False, server_default=text("false"))


class Item(Base):
    """An item of an account's catalog. The columns are the fields of the API's `Item`, and
    its notes are rows of `notes`.

    The client generates the ID, so it is unique only within the account. The number is the
    server's, from the account's counter, and the models name the item by its handle, the number
    with a check letter (app/catalog/handles.py). The times are Unix milliseconds.
    """

    __tablename__ = "items"
    __table_args__ = (UniqueConstraint("account_id", "number", name="uq_items_account_id_number"),)

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    number: Mapped[int]
    creation_time: Mapped[int] = mapped_column(BigInteger)
    last_edited_time: Mapped[int] = mapped_column(BigInteger)
    name: Mapped[str]
    colors: Mapped[list[str]] = mapped_column(ARRAY(Text))
    category: Mapped[str]
    # -1 means unknown.
    purchase_date: Mapped[int] = mapped_column(BigInteger)
    purchase_price: Mapped[float]
    annual_upkeep: Mapped[float]
    days_between_uses: Mapped[float]
    # The container's item ID, or '' for none. No foreign key, as in the frontend.
    stored_in: Mapped[str]
    is_container: Mapped[bool]
    # The JPEG thumbnail, and the photo's file name in the account's photo directory, with its
    # MIME type. An item without a photo has none of them.
    thumbnail: Mapped[bytes | None]
    photo_file: Mapped[str | None]
    photo_type: Mapped[str | None]
    # The item's notes in their order, loaded with the item, because an async session cannot
    # lazy-load. app/catalog/notes.py writes them with statements of its own.
    notes: Mapped[list["Note"]] = relationship(
        primaryjoin="and_(Item.account_id == Note.account_id, Item.id == Note.item_id)",
        foreign_keys="[Note.account_id, Note.item_id]",
        order_by="Note.position",
        lazy="selectin",
        viewonly=True,
    )
    # The item's functions in their order, loaded the same way. app/catalog/functions.py writes
    # them.
    functions: Mapped[list["ItemFunction"]] = relationship(
        primaryjoin="and_(Item.account_id == ItemFunction.account_id, Item.id == ItemFunction.item_id)",
        foreign_keys="[ItemFunction.account_id, ItemFunction.item_id]",
        order_by="ItemFunction.position",
        lazy="selectin",
        viewonly=True,
    )


class Note(Base):
    """One statement in free text about an item, or about the person when it has no item. A
    note with a related item is a link to that item, and its text says which.

    Both foreign keys to `items` include the account, so a note never points into another
    account, and an item's deletion takes its notes and the links to it.
    """

    __tablename__ = "notes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["account_id", "item_id"], ["items.account_id", "items.id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["account_id", "related_item_id"],
            ["items.account_id", "items.id"],
            ondelete="CASCADE",
        ),
        Index("ix_notes_account_id_item_id", "account_id", "item_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    item_id: Mapped[uuid.UUID | None]
    related_item_id: Mapped[uuid.UUID | None]
    # The note's place in its item's list, or in the person's
    position: Mapped[int]
    text: Mapped[str]
    # A NoteSource from app/catalog/fields.py
    source: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ItemFunction(Base):
    """One function of an item: a capability as a short phrase, such as `boils water`, with an
    embedding of its own, by which the items that share a function are found (ADR-0022).

    The foreign key includes the account, so a function never points into another account, and
    an item's deletion takes its functions. The embedding is made after the row, in a background
    task or by the refresh, so it is null until then, and `embedding_model` says which model made
    it: one of another model is stale.
    """

    __tablename__ = "item_functions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["account_id", "item_id"], ["items.account_id", "items.id"], ondelete="CASCADE"
        ),
        Index("ix_item_functions_account_id_item_id", "account_id", "item_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    item_id: Mapped[uuid.UUID]
    # The function's place in its item's list
    position: Mapped[int]
    text: Mapped[str]
    # A FunctionSource from app/catalog/fields.py
    source: Mapped[str]
    # SHA-256 of the item's text that the refresh read when it wrote or kept the function, by
    # which the next refresh knows the item's functions are current. Null for a function that the
    # person wrote, or that the recognition read from the photo.
    source_hash: Mapped[bytes | None]
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIMENSION))
    embedding_model: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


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
    # Relative to backend/knowledge/: `help/…` for the help with the app
    document_path: Mapped[str]
    # What the document is about: `advice` on belongings, or `help` with the app, which the
    # search filters by (app/knowledge/chunking.py)
    kind: Mapped[str]
    title: Mapped[str]
    # The headers, joined with " > "
    section_path: Mapped[str]
    chunker_version: Mapped[str]


class DeclutteringSession(Base):
    """A decluttering session: the item it is on, with the snapshot of its target, the
    replacements the search found and the assessment, its turns, the person's text, the agent's
    turn and what the turn billed, as the API returns them, and the outcome the person closed it
    with. One row per session. The notes and the trials that the agent writes go to their own
    tables. The foreign key to `items` includes the account, so a session never points into
    another account, and an item's deletion takes its sessions."""

    __tablename__ = "decluttering_sessions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["account_id", "item_id"], ["items.account_id", "items.id"], ondelete="CASCADE"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    item_id: Mapped[uuid.UUID]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # When the last turn was stored, or the session closed
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # `open` or `closed`
    status: Mapped[str]
    # The target as app/decluttering/schemas.py's Target renders it to JSON
    target: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # The turns as DeclutteringMessage renders them to JSON, in their order
    messages: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    # What the person decided when closing the session: `keep` or `skip`, or NULL for a session
    # closed without a decision, or still open
    outcome: Mapped[str | None]


class Trial(Base):
    """A trial of living without an item: the person sets the item aside until a day, with the
    substitutes they named, and ends the trial with an outcome. The item stays either way.

    The foreign key to `items` includes the account, so a trial never points into another
    account, and an item's deletion takes its trials. An item has at most one active trial, one
    without `ended_at`, which the partial unique index enforces. A trial that a decluttering session
    started names the session, until the session is deleted.
    """

    __tablename__ = "trials"
    __table_args__ = (
        ForeignKeyConstraint(
            ["account_id", "item_id"], ["items.account_id", "items.id"], ondelete="CASCADE"
        ),
        Index(
            "ix_trials_active_item",
            "account_id",
            "item_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    item_id: Mapped[uuid.UUID]
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("decluttering_sessions.id", ondelete="SET NULL")
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # The last day of the trial
    ends_on: Mapped[date]
    # What stands in for the item, in the person's words, or empty
    substitutes: Mapped[str]
    # `keep` or `part` once the trial has ended, and when
    outcome: Mapped[str | None]
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BeforeYouBuySession(Base):
    """A Before you buy session: the thing that the person is thinking of buying, with the
    thumbnail of its crop, the account's items nearest to it, and the turns, the person's text,
    the agent's turn and what its request billed, as the API returns them. One row per session."""

    __tablename__ = "before_you_buy_sessions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # When the last turn was stored, or the session closed
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # `open` or `closed`
    status: Mapped[str]
    # `skip` or `buy` once the session is closed
    outcome: Mapped[str | None]
    # The thing as app/before_you_buy/thing.py's BeforeYouBuyThing renders it to JSON
    thing: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # The JPEG thumbnail of the thing's crop, or none for a thing from the chat
    thumbnail: Mapped[bytes | None]
    # The IDs of the items nearest to the thing, nearest first, as strings, which the start found
    # and every turn's prompt lists
    similar_ids: Mapped[list[str]] = mapped_column(JSONB)
    # The turns as BeforeYouBuyMessage renders them to JSON, in their order
    messages: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)


class AssistantMessage(Base):
    """One exchange of the assistant chat: the person's message and the answer, as the API
    returned it. The server keeps the account's last ten exchanges, which a request replays to
    the model and the chat shows after a reload, and deletes the older ones as new ones come. The
    client makes the ID, so that a message sent again after a lost answer finds its exchange
    instead of running again."""

    __tablename__ = "assistant_messages"

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # The person's message
    text: Mapped[str]
    # The answer as app/assistant/schemas.py's AssistantResponse renders it to JSON
    answer: Mapped[dict[str, Any]] = mapped_column(JSONB)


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


class PhotoDeletion(Base):
    """A photo that the store still holds although no row names it any more, or, without a file,
    every photo of an account. The deletion of an item or an account, or the replacement of a
    photo, writes it in its own transaction, and app/catalog/photo_deletions.py deletes the photos,
    then the row. It has no foreign key, because it outlives its account."""

    __tablename__ = "photo_deletions"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    account_id: Mapped[uuid.UUID]
    # The photo's name in the store, or None for the account's whole folder
    photo_file: Mapped[str | None]
