"""The embedding entries of the catalog, kept current with the items' text.

A save deletes a stale entry and embeds the item in a background task. The backfill and the seed
embed whole accounts. Every writer compares the embedded text with the item's text under a row
lock, so an entry never holds a vector of text that the item no longer has.
"""

import json
import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.commands import RequestCounts
from app.db import SessionFactory
from app.errors import ApiError, ErrorCode
from app.llm.embeddings import MAX_TEXTS_PER_REQUEST, OpenRouterEmbeddings
from app.models import Item, ItemEmbedding, Note
from app.schemas import Usage
from app.search.template import TEMPLATE_VERSION, render, text_hash
from app.usage.service import record_usage, with_usage

logger = logging.getLogger(__name__)

# What render() reads from an item's row, besides its notes
TEMPLATE_COLUMNS = (Item.name, Item.category, Item.colors)


@dataclass
class EmbedCounts(RequestCounts):
    """What embedding accounts did, for the backfill's summary."""

    accounts: int = 0
    items: int = 0
    embedded: int = 0
    # Items that changed or went away during their request. Their next save or backfill embeds
    # them.
    changed: int = 0
    functions: int = 0


async def delete_stale_entry(session: AsyncSession, item: Item, model: str) -> str | None:
    """Delete the item's entry unless it is current, and return the text to embed, or None
    for a current entry. The caller commits."""
    text = render(item, [note.text for note in item.notes])
    of_item = (ItemEmbedding.account_id == item.account_id, ItemEmbedding.item_id == item.id)
    result = await session.execute(
        select(ItemEmbedding.text_hash, ItemEmbedding.template_version, ItemEmbedding.model).where(
            *of_item
        )
    )
    entry = result.one_or_none()
    if entry is None:
        return text
    if tuple(entry) == (text_hash(text), TEMPLATE_VERSION, model):
        return None
    await session.execute(delete(ItemEmbedding).where(*of_item))
    return text


async def _note_texts(
    session: AsyncSession, account_id: uuid.UUID, item_ids: Sequence[uuid.UUID] | None
) -> dict[uuid.UUID, list[str]]:
    """The texts of the items' notes in their order, by item: of the items with `item_ids`, or
    of every item of the account for None."""
    query = (
        select(Note.item_id, Note.text)
        .where(Note.account_id == account_id, Note.item_id.is_not(None))
        .order_by(Note.item_id, Note.position)
    )
    if item_ids is not None:
        query = query.where(Note.item_id.in_(item_ids))
    texts: dict[uuid.UUID, list[str]] = {}
    for item_id, text in await session.execute(query):
        texts.setdefault(item_id, []).append(text)
    return texts


async def store_entries(
    session: AsyncSession,
    account_id: uuid.UUID,
    model: str,
    embedded: Sequence[tuple[uuid.UUID, str, list[float]]],
) -> int:
    """Upsert the entries of the (item ID, text, vector) triples whose item still has the text,
    and return how many. The caller commits.

    The items stay locked until the commit, so a save cannot change one between the comparison
    and the upsert.
    """
    item_ids = [item_id for item_id, _, _ in embedded]
    locked = await session.execute(
        select(Item.id, *TEMPLATE_COLUMNS)
        .where(Item.account_id == account_id, Item.id.in_(item_ids))
        .order_by(Item.id)
        .with_for_update()
    )
    rows = locked.all()
    # After the lock, so that a save cannot change the notes under the comparison
    notes = await _note_texts(session, account_id, item_ids)
    current = {row.id: text_hash(render(row, notes.get(row.id, []))) for row in rows}
    created_at = datetime.now(UTC)
    entries = []
    for item_id, text, vector in embedded:
        digest = text_hash(text)
        if current.get(item_id) == digest:
            entries.append(
                {
                    "account_id": account_id,
                    "item_id": item_id,
                    "embedding": vector,
                    "model": model,
                    "template_version": TEMPLATE_VERSION,
                    "text_hash": digest,
                    "created_at": created_at,
                }
            )
    if entries:
        statement = insert(ItemEmbedding).values(entries)
        replaced = {
            column.name: statement.excluded[column.name]
            for column in ItemEmbedding.__table__.columns
            if not column.primary_key
        }
        await session.execute(
            statement.on_conflict_do_update(
                index_elements=[ItemEmbedding.account_id, ItemEmbedding.item_id], set_=replaced
            )
        )
    return len(entries)


async def embed_item(
    embeddings: OpenRouterEmbeddings,
    open_session: SessionFactory,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
    text: str,
) -> None:
    """A save's background task: embed the item's text, store the entry and record the usage.

    A failure only logs its error code, and the backfill adds the entry later. The request's log
    line is written by then, so this one is separate.
    """
    error_code: ErrorCode | None = None
    try:
        vectors, usage = await embeddings.embed([text], input_type="document")
    except ApiError as error:
        vectors, usage, error_code = [], error.usage, error.code
    fields = {} if error_code is None else {"embedding_error": error_code}
    if vectors or usage is not None:
        try:
            async with open_session() as session:
                if vectors:
                    await store_entries(
                        session, account_id, embeddings.model, [(item_id, text, vectors[0])]
                    )
                if usage is not None:
                    await record_usage(session, account_id, "embedding", usage, error_code)
                await session.commit()
        except Exception as error:
            # Only the type, because a database error's message can hold an account ID.
            fields["embedding_store_error"] = type(error).__name__
    if fields:
        logger.warning("item embedding %s", json.dumps(fields))


async def embed_account(
    session: AsyncSession,
    embeddings: OpenRouterEmbeddings,
    account_id: uuid.UUID,
    counts: EmbedCounts,
    *,
    everything: bool = False,
) -> None:
    """Embed the account's items whose entry is missing or stale, or all of them, and record
    the usage of each request. It adds to `counts`, and commits after each request.

    A failed request raises its ApiError, after recording what it billed. The entries of the
    earlier requests stay.
    """
    rows = await session.execute(
        select(
            Item.id,
            *TEMPLATE_COLUMNS,
            ItemEmbedding.text_hash,
            ItemEmbedding.template_version,
            ItemEmbedding.model,
        )
        .outerjoin(ItemEmbedding)
        .where(Item.account_id == account_id)
        .order_by(Item.id)
    )
    notes = await _note_texts(session, account_id, None)
    pending: list[tuple[uuid.UUID, str]] = []
    for row in rows:
        counts.items += 1
        text = render(row, notes.get(row.id, []))
        entry = (row.text_hash, row.template_version, row.model)
        if everything or entry != (text_hash(text), TEMPLATE_VERSION, embeddings.model):
            pending.append((row.id, text))
    counts.accounts += 1
    # No transaction stays open during the requests.
    await session.commit()

    async def record(usage: Usage, error_code: ErrorCode | None) -> None:
        counts.add_usage(usage)
        await record_usage(session, account_id, "embedding", usage, error_code)

    for start in range(0, len(pending), MAX_TEXTS_PER_REQUEST):
        batch = pending[start : start + MAX_TEXTS_PER_REQUEST]
        counts.requests += 1
        vectors = await with_usage(
            embeddings.embed([text for _, text in batch], input_type="document"), record
        )
        embedded = [
            (item_id, text, vector) for (item_id, text), vector in zip(batch, vectors, strict=True)
        ]
        stored = await store_entries(session, account_id, embeddings.model, embedded)
        await session.commit()
        counts.embedded += stored
        counts.changed += len(batch) - stored
