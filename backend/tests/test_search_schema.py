"""The search schema: the foreign key of the embedding entries, which deletes them with their
item and keeps them in their account."""

import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from sqlalchemy import func, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from app.accounts.tokens import hash_token
from app.models import EMBEDDING_DIMENSION, Account, ItemEmbedding
from tests.conftest import bearer, create_account
from tests.items import ITEM, new_id, put_item

pytestmark = pytest.mark.anyio


async def account_id_of(db_connection: AsyncConnection, token: str) -> uuid.UUID:
    account_id = await db_connection.scalar(
        select(Account.id).where(Account.token_hash == hash_token(token))
    )
    assert account_id is not None
    return account_id


def entry(account_id: uuid.UUID, item_id: str) -> dict[str, Any]:
    return {
        "account_id": account_id,
        "item_id": uuid.UUID(item_id),
        "embedding": [0.5] * EMBEDDING_DIMENSION,
        "model": "voyageai/voyage-4-lite",
        "template_version": 1,
        "text_hash": bytes(32),
        "created_at": datetime(2026, 9, 25, tzinfo=UTC),
    }


async def test_deleting_an_item_deletes_its_embedding(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token, item_id = await create_account(api), new_id()
    # The save embeds the item.
    await put_item(api, token, item_id, ITEM)
    count = select(func.count()).select_from(ItemEmbedding)
    assert await db_connection.scalar(count) == 1

    response = await api.delete(f"/api/items/{item_id}", headers=bearer(token))

    assert response.status_code == 204
    assert await db_connection.scalar(count) == 0


async def test_an_embedding_cannot_point_into_another_account(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token, other = await create_account(api), await create_account(api)
    item_id = new_id()
    await put_item(api, token, item_id, ITEM)

    with pytest.raises(IntegrityError):
        await db_connection.execute(
            insert(ItemEmbedding.__table__),
            [entry(await account_id_of(db_connection, other), item_id)],
        )
