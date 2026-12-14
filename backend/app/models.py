"""The ORM models, one per table. migrations/env.py imports this module, so Alembic sees them all."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.schemas import ChatMode
from app.before_you_buy.schemas import Outcome, SessionStatus
from app.catalog.fields import NoteSource
from app.db import Base, UtcDateTime

# The dimension of EMBEDDING_MODEL's vectors, which the embeddings client checks
# (app/llm/embeddings.py)
EMBEDDING_DIMENSION = 1024


class Account(Base):
    """An account (ADR-0043): its name, and the passkeys that sign it in."""

    __tablename__ = "accounts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    # The name as the person chose it, which Settings shows and a passkey carries
    name: Mapped[str]
    # The name as the instance compares it, whatever its case (app/auth/names.py)
    name_key: Mapped[str] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    # The number of the item created last, from which `save_item()` counts on. A number is never
    # reused, so a deleted item's number stays free.
    last_item_number: Mapped[int] = mapped_column(default=0, server_default="0")
    # The mode of the account's assistant and Before you buy sessions, `quick` or `thorough`,
    # which picks their chat model (app/llm/chat.py, ADR-0038).
    chat_mode: Mapped[ChatMode] = mapped_column(Text, default="thorough", server_default="thorough")


class Passkey(Base):
    """A passkey of an account (ADR-0034): the credential's public key, by which the server
    verifies what the passkey signs at a sign-in."""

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
    # Whether its authenticator reported, at its last use, that it is backed up, which is how a
    # passkey syncs to the person's other devices. Settings marks one that stays on its device.
    backed_up: Mapped[bool]
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    last_used_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class SignIn(Base):
    """A sign-in (ADR-0034): a device's credential, which a passkey opened and which expires. Its
    secret is stored only as a SHA-256 digest."""

    __tablename__ = "sign_ins"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    secret_hash: Mapped[bytes] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime)


class PasskeyChallenge(Base):
    """A challenge that the server issued for a passkey ceremony, until the response spends it
    or it expires. Its purpose says which ceremony, so that no response spends another
    ceremony's: a registration's and a confirmation's name the account that asked for it, a
    creation's holds what the account will be, and a sign-in's names none, because the account
    is not known before the passkey answers."""

    __tablename__ = "passkey_challenges"

    challenge: Mapped[bytes] = mapped_column(primary_key=True)
    # One of the purposes in app/auth/passkeys.py
    purpose: Mapped[str]
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    # A sign-in with a code's: the code's SHA-256, so that a code spent or replaced meanwhile
    # adds no passkey
    code_hash: Mapped[bytes | None]
    # A creation's: the name, the ID that the account will get, which is the passkey's user handle
    # and names no row yet, and whether the sign-up password matched, so that the creation asks
    # for it once
    name: Mapped[str | None]
    new_account_id: Mapped[uuid.UUID | None]
    signup_password_matched: Mapped[bool | None]
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime)


class OneTimeCode(Base):
    """An account's one-time code (ADR-0043), which brings in a device that reaches no passkey of
    the account. An account has one at a time, and the database holds only its SHA-256."""

    __tablename__ = "one_time_codes"

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    code_hash: Mapped[bytes]
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime)
    # Whether whoever runs the instance printed it, a recovery code, which ends every other
    # sign-in of the account as it signs a device in; a code from Settings ends none.
    recovery: Mapped[bool]


class Item(Base):
    """An item of an account's catalog. Its fields and its functions are in its payload
    (app/catalog/content.py), the links and the times in columns of their own, and its notes are
    rows of `notes`.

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
    creation_time: Mapped[int]
    last_edited_time: Mapped[int]
    # The fields of the item that a client sets, but the container, and its functions, as JSON
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    # The container's item ID, or '' for none. No foreign key, as in the frontend.
    stored_in: Mapped[str]
    # The JPEG thumbnail, which only its route reads, so a read of items does not load it, and the
    # photo's file name in the account's photo directory, with its MIME type. An item without a
    # photo has none of them.
    thumbnail: Mapped[bytes | None] = mapped_column(deferred=True)
    photo_file: Mapped[str | None]
    photo_type: Mapped[str | None]
    # The photo as it was before its background was blurred, a file in the same directory whose
    # extension gives its type, while the item's photo is the blurred one, or None
    # (docs/adr/0044-background-blur-by-a-model-in-the-image.md)
    original_photo_file: Mapped[str | None]
    # The item's embedding and its functions' embeddings, each in a column of its own, which only
    # the searches read, so a read of items does not load them (app/search/vectors.py), and the
    # model that made them, or None for an item without any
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
        # The deletion of an item looks for the links to it
        Index("ix_notes_account_id_related_item_id", "account_id", "related_item_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    item_id: Mapped[uuid.UUID | None]
    related_item_id: Mapped[uuid.UUID | None]
    # The note's place in its item's list, or in the person's
    position: Mapped[int]
    text: Mapped[str]
    source: Mapped[NoteSource] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)


class KnowledgeChunk(Base):
    """A chunk of the knowledge-base library, shared by all accounts. Its text is also a row of `knowledge_chunks_fts`, the full-text index, which only the migration and
    app/knowledge/store.py know."""

    __tablename__ = "knowledge_chunks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    content: Mapped[str]
    # The chunk's vector as 32-bit floats, little-endian
    embedding: Mapped[bytes]
    # Relative to backend/knowledge/: `help/…` for the help with the app
    document_path: Mapped[str]
    # What the document is about: `advice` on belongings, or `help` with the app, which the
    # search filters by (app/knowledge/chunking.py)
    kind: Mapped[str]
    title: Mapped[str]
    # The headers, joined with " > "
    section_path: Mapped[str]
    chunker_version: Mapped[str]


class PairVerdict(Base):
    """What the judge of the search for replaceable things said of a pair of an account's items
    (ADR-0036): whether either could go because the other does its job, kept so that a later
    search judges only the pairs that are new. One row per pair, the first item the one whose
    ID sorts first.

    The foreign keys to `items` include the account, so a verdict never points into another
    account, and the deletion of either item takes it.
    """

    __tablename__ = "pair_verdicts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["account_id", "first_item_id"], ["items.account_id", "items.id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["account_id", "second_item_id"], ["items.account_id", "items.id"], ondelete="CASCADE"
        ),
        Index(
            "ix_pair_verdicts_pair", "account_id", "first_item_id", "second_item_id", unique=True
        ),
        # The deletion of an item looks for the verdicts that name it second
        Index("ix_pair_verdicts_account_id_second_item_id", "account_id", "second_item_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    first_item_id: Mapped[uuid.UUID]
    second_item_id: Mapped[uuid.UUID]
    # The verdict with the hash of what the judge read of the two items
    # (app/decluttering/verdicts.py)
    verdict: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)


class BeforeYouBuySession(Base):
    """A Before you buy session: the thing that the person is thinking of buying, with the
    thumbnail of its crop, the account's items nearest to it, and the turns, the person's text,
    the agent's turn and what its request billed, as the API returns them. One row per session."""

    __tablename__ = "before_you_buy_sessions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    # When the last turn was stored, or the session closed
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime)
    status: Mapped[SessionStatus] = mapped_column(Text)
    # Once the session is closed
    outcome: Mapped[Outcome | None] = mapped_column(Text)
    # The thing as app/before_you_buy/thing.py's BeforeYouBuyThing renders it to JSON
    thing: Mapped[dict[str, Any]] = mapped_column(JSON)
    # The JPEG thumbnail of the thing's crop, or none for a thing from the chat
    thumbnail: Mapped[bytes | None]
    # The IDs of the items nearest to the thing, nearest first, as strings, which the start found
    # and every turn's prompt lists
    similar_ids: Mapped[list[str]] = mapped_column(JSON)
    # The turns as BeforeYouBuyMessage renders them to JSON, in their order
    messages: Mapped[list[dict[str, Any]]] = mapped_column(JSON)


class AssistantMessage(Base):
    """One exchange of the assistant chat: the person's message and the answer, as the API
    returned it. The server keeps the account's latest exchanges, which a request replays to the
    model and the chat shows after a reload, and folds the older ones into the account's
    `AssistantSummary` (app/assistant/history.py). The client makes the ID, so that a message
    sent again after a lost answer finds its exchange instead of running again."""

    __tablename__ = "assistant_messages"

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    # The person's message
    text: Mapped[str]
    # The answer as app/assistant/schemas.py's AssistantResponse renders it to JSON
    answer: Mapped[dict[str, Any]] = mapped_column(JSON)


class AssistantSummary(Base):
    """The summary of the account's assistant conversation before its stored exchanges, which the
    chat model wrote as the older exchanges left the conversation (app/assistant/summary.py). A
    request puts it in the assistant's prompt; the chat does not show it, and *Clear chat* deletes
    it with the exchanges."""

    __tablename__ = "assistant_summaries"

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    # Counts the summary's writes, so that a fold that another one overtook writes nothing
    revision: Mapped[int]
    text: Mapped[str]


class UsageRecord(Base):
    """What the provider billed for one request of an account, failed requests included."""

    __tablename__ = "usage_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    # A UsageKind from app/usage/service.py
    kind: Mapped[str]
    model: Mapped[str]
    prompt_tokens: Mapped[int]
    completion_tokens: Mapped[int]
    total_tokens: Mapped[int]
    cost_cents: Mapped[float]
    # Set when the billed request failed
    error_code: Mapped[str | None]


class BackgroundBlurWorker(Base):
    """A worker of the background blur that runs, or that stopped unexpectedly
    (docs/adr/0044-background-blur-by-a-model-in-the-image.md). The server writes the row as the
    worker starts and deletes it when the worker ends as it should, so that what stays tells
    whether the instance has too little memory for its model (app/background_blur/stops.py)."""

    __tablename__ = "background_blur_workers"

    id: Mapped[int] = mapped_column(primary_key=True)
    # The BACKGROUND_BLUR_MODEL that it ran
    model: Mapped[str]
    started_at: Mapped[datetime] = mapped_column(UtcDateTime)
    # Null while it runs. Otherwise when the server learned of its stop: at once, or at the next
    # start for a worker that ran when the whole server stopped
    stopped_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    # Its exit status, negative for the signal that stopped it, as -9 is SIGKILL, which Linux
    # sends when the memory runs out; null for a worker that stopped with the server
    exit_status: Mapped[int | None]
