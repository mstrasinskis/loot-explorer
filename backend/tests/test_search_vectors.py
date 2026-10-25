"""The items' vectors, sealed in their rows: app/search/vectors.py."""

import math
import os
import uuid

import httpx
import numpy as np
import pytest
import respx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.crypto import KEY_BYTES, Key, SealError
from app.models import Item
from app.search.template import TEMPLATE_VERSION
from app.search.vectors import (
    AccountVectors,
    ItemVectors,
    distance_key,
    open_vectors,
    seal_vectors,
)
from tests.conftest import create_account
from tests.helpers import EMBEDDING_MODEL, direction, embeddings_body
from tests.items import ITEM, function, new_id, put_item
from tests.vectors import keyed_account, stored_vectors

pytestmark = pytest.mark.anyio

KEY = Key(os.urandom(KEY_BYTES))
ITEM_ID = uuid.uuid4()


def vectors() -> ItemVectors:
    opened = ItemVectors()
    opened.set_embedding(direction(0.1, 0.2), "Kettle")
    opened.set_function("boils water", direction(1, 0))
    opened.set_function("keeps water hot", direction(0, 1))
    return opened


def test_the_vectors_open_as_they_were_sealed() -> None:
    opened = open_vectors(KEY, ITEM_ID, seal_vectors(KEY, ITEM_ID, vectors()))

    assert opened.is_current("Kettle")
    assert opened.template_version == TEMPLATE_VERSION
    # As 32-bit floats, as the provider's vectors arrive
    assert opened.embedding is not None
    assert opened.embedding.tolist() == np.float32(direction(0.1, 0.2)).tolist()
    assert list(opened.functions) == ["boils water", "keeps water hot"]
    assert opened.functions["keeps water hot"].tolist() == direction(0, 1)


def test_functions_without_an_embedding_open_without_one() -> None:
    sealed = vectors()
    sealed.fit_embedding("Electric kettle")

    opened = open_vectors(KEY, ITEM_ID, seal_vectors(KEY, ITEM_ID, sealed))

    assert (opened.embedding, opened.text_hash, opened.template_version) == (None, None, None)
    assert list(opened.functions) == ["boils water", "keeps water hot"]


def test_no_vectors_are_no_value() -> None:
    assert seal_vectors(KEY, ITEM_ID, ItemVectors()) is None
    assert open_vectors(KEY, ITEM_ID, None) == ItemVectors()


def test_the_vectors_open_only_with_their_key_in_their_item() -> None:
    sealed = seal_vectors(KEY, ITEM_ID, vectors())

    with pytest.raises(SealError):
        open_vectors(Key(os.urandom(KEY_BYTES)), ITEM_ID, sealed)
    # Copied into another row, they do not open either.
    with pytest.raises(SealError):
        open_vectors(KEY, uuid.uuid4(), sealed)


def test_fitting_the_functions_keeps_the_listed_ones_in_their_order() -> None:
    opened = vectors()

    assert opened.fit_functions(["keeps water hot", "whistles", "boils water"])
    assert list(opened.functions) == ["keeps water hot", "boils water"]
    assert not opened.fit_functions(["keeps water hot", "boils water"])


def test_a_zero_vector_lies_after_every_other() -> None:
    zero, near = ItemVectors(), ItemVectors()
    zero.set_embedding([0.0] * len(direction(1)), "Zero")
    near.set_embedding(direction(1, 1), "Near")
    account = AccountVectors.of([(uuid.uuid4(), "Zero", zero), (uuid.uuid4(), "Near", near)])

    distances = account.embedding_distances(direction(1, 0))

    assert math.isnan(distances[0])
    assert distances[1] == pytest.approx(1 - math.sqrt(0.5))
    assert sorted(range(2), key=lambda row: distance_key(distances[row])) == [1, 0]


async def test_the_row_holds_the_vectors_sealed_and_none_of_the_texts(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    token, item_id = await create_account(api), new_id()
    kettle = ITEM | {"name": "Kettle", "functions": [function("boils water")]}
    embeddings_route.mock(
        side_effect=[
            httpx.Response(200, json=embeddings_body(direction(1, 0))),
            httpx.Response(200, json=embeddings_body(direction(0, 1))),
        ]
    )

    await put_item(api, token, item_id, kettle)

    row = (
        await db_connection.execute(
            select(Item.vectors, Item.embedding_model).where(Item.id == uuid.UUID(item_id))
        )
    ).one()
    assert row.embedding_model == EMBEDDING_MODEL
    assert row.vectors is not None
    assert b"boils water" not in row.vectors
    account = await keyed_account(db_connection, token)
    stored = (await stored_vectors(db_connection, account))[uuid.UUID(item_id)].vectors
    assert stored.embedding is not None
    assert (stored.embedding.tolist(), list(stored.functions)) == (direction(1, 0), ["boils water"])
