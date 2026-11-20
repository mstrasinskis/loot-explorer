"""The refresh of the functions: for every item of the account, one call to the chat model over
the item's text, unless its functions came from that text already, then the embedding of the
functions without a vector. The functions the person wrote stay, and an item edited during its
call keeps what it had, for the next refresh (ADR-0022)."""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from functools import partial

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.content import OpenItem, content_of, open_item, seal_content
from app.catalog.fields import MAX_FUNCTIONS_PER_ITEM
from app.catalog.functions import merge_functions
from app.catalog.schemas import FunctionInput
from app.config import Settings
from app.crypto import Key
from app.db import lock_database
from app.dependencies import RecordUsage
from app.functions.extraction import extract_functions
from app.functions.schemas import RefreshOutcome
from app.llm.embeddings import OpenRouterEmbeddings
from app.models import Item
from app.schemas import unix_ms
from app.search.functions import embed_item_functions, fit_function_vectors
from app.search.template import render, text_hash
from app.usage.service import with_usage


@dataclass(frozen=True)
class RefreshedItem:
    """One item's step of the run: its place, what happened to its functions, and how many it
    has now."""

    index: int
    total: int
    item_id: uuid.UUID
    name: str
    outcome: RefreshOutcome
    function_count: int


async def _read_item(
    session: AsyncSession, key: Key, account_id: uuid.UUID, item_id: uuid.UUID, *, lock: bool
) -> OpenItem | None:
    """The item as it is now, opened with its notes, past what the session loaded before, and
    under the write lock until the commit when `lock`."""
    if lock:
        await lock_database(session)
    item = await session.scalar(
        select(Item)
        .where(Item.account_id == account_id, Item.id == item_id)
        .execution_options(populate_existing=True)
    )
    if item is None:
        return None
    await session.refresh(item, ["notes"])
    return open_item(key, item)


def _text(item: OpenItem) -> str:
    return render(item, [note.text for note in item.notes])


async def refresh_functions(
    session: AsyncSession,
    key: Key,
    account_id: uuid.UUID,
    *,
    client: httpx.AsyncClient,
    settings: Settings,
    embeddings: OpenRouterEmbeddings,
    record: RecordUsage,
) -> AsyncIterator[RefreshedItem]:
    """Refresh the functions of the account's items, one at a time in the order of their IDs,
    and yield each item's step once it is done.

    An item whose functions carry the hash of its text is current: the model read that text
    already, and it is not asked again. Otherwise the model gets the text, with no transaction
    open during the call, and then, under the write lock, the item's text is compared again: an item
    edited meanwhile is `changed` and keeps its functions, so that the next refresh reads the
    edit, and any other gets the model's functions after the person's own, under the text's
    hash. Last, the item's functions without a current embedding are embedded, those of a
    current item too, which makes up for an embedding that failed. `record` gets each call that
    the provider billed, under `functions` or `embedding`. Raises ApiError when a call fails,
    after recording what it billed; the items before it keep their new functions.
    """
    item_ids = list(
        await session.scalars(
            select(Item.id).where(Item.account_id == account_id).order_by(Item.id)
        )
    )
    await session.commit()
    record_functions = partial(record, "functions")
    record_embedding = partial(record, "embedding")
    for index, item_id in enumerate(item_ids, 1):
        item = await _read_item(session, key, account_id, item_id, lock=False)
        if item is None:
            # Deleted since the run began
            await session.commit()
            continue
        text = _text(item)
        digest = text_hash(text)
        outcome: RefreshOutcome = "current"
        count = len(item.functions)
        if not any(function.source_hash == digest for function in item.functions):
            # Ends the read's transaction, so that none is open during the call.
            await session.commit()
            generated = await with_usage(
                extract_functions(client, settings, text), record_functions
            )
            item = await _read_item(session, key, account_id, item_id, lock=True)
            if item is None:
                await session.commit()
                continue
            if text_hash(_text(item)) != digest:
                outcome = "changed"
                count = len(item.functions)
            else:
                outcome = "generated"
                own = [
                    FunctionInput(text=function.text, source="user")
                    for function in item.functions
                    if function.source == "user"
                ]
                own_texts = {function.text for function in own}
                fresh = [
                    FunctionInput(text=text, source="refresh")
                    for text in generated
                    if text not in own_texts
                ]
                functions = merge_functions(
                    item.functions,
                    (own + fresh)[:MAX_FUNCTIONS_PER_ITEM],
                    unix_ms(datetime.now(UTC)),
                    source_hash=digest,
                )
                # The item's edit time stays: the person edited nothing.
                content = replace(content_of(item), functions=functions)
                await session.execute(
                    update(Item)
                    .where(Item.account_id == account_id, Item.id == item_id)
                    .values(payload=seal_content(key, item_id, content))
                    .execution_options(synchronize_session=False)
                )
                await fit_function_vectors(session, key, account_id, item_id, embeddings.model)
                count = len(functions)
        await session.commit()
        await embed_item_functions(session, embeddings, key, account_id, item_id, record_embedding)
        yield RefreshedItem(index, len(item_ids), item_id, item.name, outcome, count)
