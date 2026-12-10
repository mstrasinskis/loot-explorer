"""The items' vectors in their rows: app/search/vectors.py."""

import math
import uuid

import httpx
import numpy as np
import pytest
import respx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.models import Item
from app.search.template import TEMPLATE_VERSION
from app.search.vectors import (
    AccountVectors,
    ItemVectors,
    StoredVectors,
    distance_key,
    pack_vectors,
    quantize,
    read_function_embeddings,
    read_item_embeddings,
    unpack_vectors,
)
from tests.conftest import create_account, db_session
from tests.helpers import EMBEDDING_MODEL, direction, embeddings_body
from tests.items import ITEM, function, new_id, put_item
from tests.vectors import account_of, stored_vectors

pytestmark = pytest.mark.anyio


def vectors() -> ItemVectors:
    made = ItemVectors()
    made.set_embedding(direction(0.25, 1), "Kettle")
    made.set_function("boils water", direction(1, 0))
    made.set_function("keeps water hot", direction(0, 1))
    return made


def test_a_vector_is_kept_as_8_bit_integers() -> None:
    vector = np.random.default_rng(1).normal(size=len(direction(1)))

    kept = quantize(vector)

    assert kept.dtype == np.int8 and int(np.abs(kept).max()) == 127
    assert float(kept @ vector / np.linalg.norm(kept) / np.linalg.norm(vector)) > 0.9999
    assert quantize(kept).tolist() == kept.tolist()
    assert quantize(direction(0.25, 1)).tolist() == direction(32, 127)
    assert not quantize([0.0] * len(direction(1))).any()


def test_the_vectors_unpack_as_they_were_packed() -> None:
    unpacked = unpack_vectors(pack_vectors(vectors()))

    assert unpacked.is_current("Kettle")
    assert unpacked.template_version == TEMPLATE_VERSION
    assert unpacked.embedding is not None
    assert unpacked.embedding.tolist() == direction(32, 127)
    assert list(unpacked.functions) == ["boils water", "keeps water hot"]
    assert unpacked.functions["keeps water hot"].tolist() == direction(0, 127)


def test_functions_without_an_embedding_unpack_without_one() -> None:
    packed = vectors()
    packed.fit_embedding("Electric kettle")

    unpacked = unpack_vectors(pack_vectors(packed))

    assert (unpacked.embedding, unpacked.text_hash, unpacked.template_version) == (
        None,
        None,
        None,
    )
    assert list(unpacked.functions) == ["boils water", "keeps water hot"]


def test_each_column_unpacks_alone() -> None:
    packed = pack_vectors(vectors())

    embedding = unpack_vectors(StoredVectors(embedding=packed.embedding))
    functions = unpack_vectors(StoredVectors(function_embeddings=packed.function_embeddings))

    assert embedding.is_current("Kettle") and not embedding.functions
    assert functions.embedding is None and list(functions.functions) == [
        "boils water",
        "keeps water hot",
    ]


def test_no_vectors_are_no_value() -> None:
    assert pack_vectors(ItemVectors()) == StoredVectors()
    assert unpack_vectors(StoredVectors()) == ItemVectors()


def test_fitting_the_functions_keeps_the_listed_ones_in_their_order() -> None:
    fitted = vectors()

    assert fitted.fit_functions(["keeps water hot", "whistles", "boils water"])
    assert list(fitted.functions) == ["keeps water hot", "boils water"]
    assert not fitted.fit_functions(["keeps water hot", "boils water"])


def test_a_zero_vector_lies_after_every_other() -> None:
    zero, near = ItemVectors(), ItemVectors()
    zero.set_embedding([0.0] * len(direction(1)), "Zero")
    near.set_embedding(direction(1, 1), "Near")
    account = AccountVectors.of([(uuid.uuid4(), "Zero", zero), (uuid.uuid4(), "Near", near)])

    distances = account.embedding_distances(direction(1, 0))

    assert math.isnan(distances[0])
    assert distances[1] == pytest.approx(1 - math.sqrt(0.5))
    assert sorted(range(2), key=lambda row: distance_key(distances[row])) == [1, 0]


async def test_the_row_holds_the_vectors_of_its_model(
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
            select(Item.embedding, Item.function_embeddings, Item.embedding_model).where(
                Item.id == uuid.UUID(item_id)
            )
        )
    ).one()
    assert row.embedding_model == EMBEDDING_MODEL
    assert row.embedding is not None and row.function_embeddings is not None
    account = await account_of(db_connection, token)
    stored = (await stored_vectors(db_connection, account))[uuid.UUID(item_id)].vectors
    assert stored.embedding is not None
    assert (stored.embedding.tolist(), list(stored.functions)) == (
        direction(127, 0),
        ["boils water"],
    )
    assert stored.functions["boils water"].tolist() == direction(0, 127)


async def test_a_search_reads_only_the_vectors_it_compares(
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
    account = await account_of(db_connection, token)
    async with db_session(db_connection) as session:
        items = await read_item_embeddings(session, account.id, EMBEDDING_MODEL)
        functions = await read_function_embeddings(session, account.id, EMBEDDING_MODEL)

    assert items.item_ids == [uuid.UUID(item_id)] and not items.function_texts
    assert not functions.item_ids and functions.function_texts == ["boils water"]
