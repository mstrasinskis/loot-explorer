"""The ORM models, one per table. migrations/env.py imports this module, so Alembic sees them all."""

import uuid
from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

# The dimension of EMBEDDING_MODEL's vectors. A model of another dimension needs a migration.
EMBEDDING_DIMENSION = 1024


class Account(Base):
    """An account. It has no personal data, and its token, when it has one, is stored only as a
    SHA-256 digest. An account created with a passkey has none, until Settings makes a backup
    token, so the two columns of the token are NULL together."""

    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint(
            "(token_hash IS NULL) = (wrapped_key IS NULL)", name="ck_accounts_token_with_its_key"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    token_hash: Mapped[bytes | None] = mapped_column(unique=True)
    # The account key, which seals the account's data, sealed by a key that only the token
    # derives (app/auth/keys.py, ADR-0028)
    wrapped_key: Mapped[bytes | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # The number of the item created last, from which `save_item()` counts on. A number is never
    # reused, so a deleted item's number stays free.
    last_item_number: Mapped[int] = mapped_column(default=0, server_default="0")


class Passkey(Base):
    """A passkey of an account (ADR-0030): the credential's public key, by which the server
    verifies what the passkey signs, and the account key sealed by a key that only the passkey's
    PRF bytes derive, which the browser with the passkey gets at each sign-in."""

    __tablename__ = "passkeys"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    # The credential's ID, by which the browser names it, and its COSE public key
    credential_id: Mapped[bytes] = mapped_column(unique=True)
    public_key: Mapped[bytes]
    # The authenticator's count of the passkey's signatures, 0 from the synced ones
    sign_count: Mapped[int]
    # What the person named it, to tell it from the others in Settings
    label: Mapped[str]
    wrapped_key: Mapped[bytes]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SignIn(Base):
    """A sign-in (ADR-0030): a device's credential, which a passkey opened and which expires. Its
    secret is stored only as a SHA-256 digest, and the account key sealed by a key derived from
    it, as the token's in `accounts`."""

    __tablename__ = "sign_ins"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    secret_hash: Mapped[bytes] = mapped_column(unique=True)
    wrapped_key: Mapped[bytes]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PasskeyChallenge(Base):
    """A challenge that the server issued for a passkey ceremony, until the response spends it
    or it expires. Its purpose says which ceremony, so that no response spends another
    ceremony's: a registration's names the account that asked for it, a creation's names the
    ID that the new account will get, and a sign-in's names none, because the account is not
    known before the passkey answers."""

    __tablename__ = "passkey_challenges"

    challenge: Mapped[bytes] = mapped_column(primary_key=True)
    # One of the purposes in app/auth/passkeys.py
    purpose: Mapped[str]
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE")
    )
    # No foreign key: the account does not exist until the creation's response verifies.
    new_account_id: Mapped[uuid.UUID | None]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Item(Base):
    """An item of an account's catalog. Its fields and its functions are sealed in its payload
    (app/catalog/content.py, ADR-0028), the links and the times stay open, and its notes are rows
    of `notes`.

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
    # The fields of the item that a client sets, but the container, and its functions, sealed by
    # the account key
    payload: Mapped[bytes]
    # The container's item ID, or '' for none. No foreign key, as in the frontend.
    stored_in: Mapped[str]
    # The JPEG thumbnail, sealed by the account key, which only its route reads, so a read of
    # items does not load it, and the photo's file name in the account's photo directory, with its
    # MIME type. An item without a photo has none of them.
    thumbnail: Mapped[bytes | None] = mapped_column(deferred=True)
    photo_file: Mapped[str | None]
    photo_type: Mapped[str | None]
    # The item's embedding and its functions' embeddings, each sealed by the account key in a
    # column of its own, which only the searches read, so a read of items does not load them
    # (app/search/vectors.py, ADR-0028), and the model that made them, or None for an item
    # without any
    embedding: Mapped[bytes | None] = mapped_column(deferred=True)
    function_embeddings: Mapped[bytes | None] = mapped_column(deferred=True)
    embedding_model: Mapped[str | None]
    # The item's notes in their order, loaded with the item, because an async session cannot
    # lazy-load. app/catalog/notes.py writes them with statements of its own.
    notes: Mapped[list["Note"]] = relationship(
        primaryjoin="and_(Item.account_id == Note.account_id, Item.id == Note.item_id)",
        foreign_keys="[Note.account_id, Note.item_id]",
        order_by="Note.position",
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
    # Sealed by the account key (app/catalog/content.py)
    text: Mapped[bytes]
    # A NoteSource from app/catalog/fields.py
    source: Mapped[str]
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
    # The target as app/decluttering/schemas.py's Target renders it to JSON, sealed by the account
    # key
    target: Mapped[bytes]
    # The turns as DeclutteringMessage renders them to JSON, in their order, sealed by the account
    # key
    messages: Mapped[bytes]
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
    # What stands in for the item, in the person's words, or empty, sealed by the account key
    substitutes: Mapped[bytes]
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
    # The thing as app/before_you_buy/thing.py's BeforeYouBuyThing renders it to JSON, sealed by
    # the account key
    thing: Mapped[bytes]
    # The JPEG thumbnail of the thing's crop, sealed by the account key, or none for a thing from
    # the chat
    thumbnail: Mapped[bytes | None]
    # The IDs of the items nearest to the thing, nearest first, as strings, which the start found
    # and every turn's prompt lists
    similar_ids: Mapped[list[str]] = mapped_column(JSONB)
    # The turns as BeforeYouBuyMessage renders them to JSON, in their order, sealed by the account
    # key
    messages: Mapped[bytes]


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
    # The person's message as a JSON string, sealed by the account key
    text: Mapped[bytes]
    # The answer as app/assistant/schemas.py's AssistantResponse renders it to JSON, sealed by the
    # account key
    answer: Mapped[bytes]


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
