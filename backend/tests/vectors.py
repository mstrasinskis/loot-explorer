"""Helpers for the tests of the items' content and vectors in the item's row
(app/catalog/content.py, app/search/vectors.py): the account of a sign-in's secret, the account's
items and vectors as a test compares them, and an item's vectors changed in place, as a test
makes one stale."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.auth.accounts import add_account
from app.auth.tokens import hash_token
from app.catalog.content import ItemContent, load_content
from app.models import Item, SignIn
from app.search.vectors import ItemVectors, StoredVectors, pack_vectors, quantize, unpack_vectors
from tests.helpers import EMBEDDING_MODEL

Database = AsyncConnection | AsyncSession

# How far a similarity of two vectors as the item keeps them may lie from the provider's vectors',
# in the few dimensions of the tests' vectors.
KEPT_SIMILARITY = 0.002


def kept(values: list[float]) -> list[int]:
    """`values` as the item keeps them, 8-bit integers."""
    return quantize(values).tolist()


@dataclass(frozen=True)
class AccountRef:
    """An account by its ID, as a route has it once the sign-in is checked."""

    id: uuid.UUID


async def account_of(db: Database, secret: str) -> AccountRef:
    """The account of the sign-in that `secret` opens."""
    account_id = await db.scalar(
        select(SignIn.account_id).where(SignIn.secret_hash == hash_token(secret))
    )
    assert account_id is not None
    return AccountRef(account_id)


async def added_account(session: AsyncSession) -> AccountRef:
    """A new account, created as the seed creates one."""
    account = add_account(session, f"person-{uuid.uuid4().hex[:12]}", "", datetime.now(UTC))
    await session.commit()
    return AccountRef(account.id)


async def stored_contents(db: Database, account: AccountRef) -> dict[uuid.UUID, ItemContent]:
    """The payload of each of the account's items, by the item's ID, in the order of the IDs."""
    rows = await db.execute(
        select(Item.id, Item.payload).where(Item.account_id == account.id).order_by(Item.id)
    )
    return {row.id: load_content(row.payload) for row in rows}


async def function_texts(db: Database, account: AccountRef, item_id: uuid.UUID) -> list[str]:
    """The texts of the item's functions, in their order."""
    return [function.text for function in (await stored_contents(db, account))[item_id].functions]


@dataclass(frozen=True)
class ModelVectors:
    """An item's vectors as its row holds them, with the model that made them."""

    model: str | None
    vectors: ItemVectors


async def stored_vectors(db: Database, account: AccountRef) -> dict[uuid.UUID, ModelVectors]:
    """The vectors of each of the account's items, by the item's ID, in the order of the IDs."""
    rows = await db.execute(
        select(Item.id, Item.embedding, Item.function_embeddings, Item.embedding_model)
        .where(Item.account_id == account.id)
        .order_by(Item.id)
    )
    return {
        row.id: ModelVectors(
            row.embedding_model,
            unpack_vectors(StoredVectors(row.embedding, row.function_embeddings)),
        )
        for row in rows
    }


async def item_embeddings(db: Database, account: AccountRef) -> list[dict[str, Any]]:
    """The items' embeddings, each with its item, its model, its text hash and its template
    version."""
    return [
        {
            "item_id": item_id,
            "embedding": stored.vectors.embedding.tolist(),
            "model": stored.model,
            "text_hash": stored.vectors.text_hash,
            "template_version": stored.vectors.template_version,
        }
        for item_id, stored in (await stored_vectors(db, account)).items()
        if stored.vectors.embedding is not None
    ]


async def function_vectors(
    db: Database, account: AccountRef, item_id: uuid.UUID | None = None
) -> list[dict[str, Any]]:
    """The account's functions, or the item's, in the order of their items' IDs and their places,
    each with its embedding and the model that made it, None for a function without one, and its
    source hash."""
    stored = await stored_vectors(db, account)
    functions = []
    for owner, content in (await stored_contents(db, account)).items():
        if item_id is not None and owner != item_id:
            continue
        for function in content.functions:
            vector = stored[owner].vectors.functions.get(function.text)
            functions.append(
                {
                    "text": function.text,
                    "embedding": None if vector is None else vector.tolist(),
                    "embedding_model": None if vector is None else stored[owner].model,
                    "source_hash": function.source_hash,
                }
            )
    return functions


async def change_vectors(
    db: Database,
    account: AccountRef,
    item_id: uuid.UUID,
    change: Callable[[ItemVectors], object],
    *,
    model: str = EMBEDDING_MODEL,
) -> None:
    """Read the item's vectors, let `change` change them, and write them back as vectors of
    `model`."""
    row = (
        await db.execute(
            select(Item.embedding, Item.function_embeddings).where(
                Item.account_id == account.id, Item.id == item_id
            )
        )
    ).one()
    vectors = unpack_vectors(StoredVectors(*row))
    change(vectors)
    packed = pack_vectors(vectors)
    await db.execute(
        update(Item)
        .where(Item.account_id == account.id, Item.id == item_id)
        .values(
            embedding=packed.embedding,
            function_embeddings=packed.function_embeddings,
            embedding_model=None if packed == StoredVectors() else model,
        )
        .execution_options(synchronize_session=False)
    )


def drop_embedding(vectors: ItemVectors) -> None:
    vectors.embedding = vectors.text_hash = vectors.template_version = None
