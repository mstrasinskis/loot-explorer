"""The item API: saving, reading and deleting items, validation, normalization, and isolation
between accounts."""

import copy
import json
import math
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from app.schemas import unix_ms
from tests.conftest import bearer, create_account

pytestmark = pytest.mark.anyio

# A valid ItemInput, as the frontend's form produces it.
ITEM: dict[str, Any] = {
    "name": "Canvas tote bag",
    "description": "Natural canvas shopping tote with long handles",
    "longDescription": None,
    "size": "M",
    "tags": ["tote", "canvas", "shopping"],
    "color": "beige",
    "material": "canvas",
    "purchaseDate": -1,
    "purchaseDateInput": "unknown",
    "purchasePrice": 12,
    "annualUpkeep": 0,
    "annualUsageFrequency": 7,
    "usageFrequencyInput": {"mode": "stable"},
    "storedIn": "",
    "isContainer": False,
    "isPresent": False,
    "category": "bags",
    "weight": 0.3,
    "volumeEstimate": {
        "dimensionsCm": {"width": 38, "height": 42, "depth": 2},
        "compressibility": "high",
        "confidence": 0.7,
    },
    "orientation": "vertical",
}
SNAPSHOT_FIELDS = (
    "name",
    "description",
    "longDescription",
    "size",
    "tags",
    "color",
    "material",
    "weight",
    "category",
    "orientation",
)
NOT_FOUND = {"error": {"code": "not_found", "message": "No item has this ID."}, "usage": None}


def now_ms() -> int:
    return unix_ms(datetime.now(UTC))


def new_id() -> str:
    return str(uuid.uuid4())


def snapshot(item: dict[str, Any]) -> dict[str, Any]:
    return {key: copy.deepcopy(item[key]) for key in SNAPSHOT_FIELDS}


def without(item: dict[str, Any], key: str) -> dict[str, Any]:
    return {name: value for name, value in item.items() if name != key}


async def put_item(
    api: httpx.AsyncClient, token: str, item_id: str, item: dict[str, Any]
) -> httpx.Response:
    # json.dumps, unlike httpx, writes NaN and infinity, so the invalid cases reach the server.
    return await api.put(
        f"/api/items/{item_id}",
        content=json.dumps(item),
        headers={"Content-Type": "application/json", **bearer(token)},
    )


async def list_items(api: httpx.AsyncClient, token: str) -> list[dict[str, Any]]:
    response = await api.get("/api/items", headers=bearer(token))
    assert response.status_code == 200
    return response.json()["items"]


async def get_item(api: httpx.AsyncClient, token: str, item_id: str) -> httpx.Response:
    return await api.get(f"/api/items/{item_id}", headers=bearer(token))


async def test_put_creates_an_item_that_the_other_routes_return(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    item_id = new_id()

    before = now_ms()
    response = await put_item(api, token, item_id, ITEM)
    after = now_ms()

    assert response.status_code == 201
    item = response.json()
    assert before <= item["creationTime"] <= after
    # Without a detected snapshot in the body, the server copies the item's own fields.
    assert item == ITEM | {
        "id": item_id,
        "creationTime": item["creationTime"],
        "lastEditedTime": item["creationTime"],
        "detected": snapshot(ITEM),
    }
    read = await get_item(api, token, item_id)
    assert read.status_code == 200
    assert read.json() == item
    assert await list_items(api, token) == [item]


async def test_put_replaces_an_item_but_keeps_its_creation_time_and_snapshot(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    item_id = new_id()
    recognized = snapshot(ITEM) | {"name": "Tote bag", "size": "L"}
    created = (await put_item(api, token, item_id, ITEM | {"detected": recognized})).json()
    assert created["detected"] == recognized

    before = now_ms()
    response = await put_item(
        api, token, item_id, ITEM | {"name": "Beach bag", "detected": snapshot(ITEM)}
    )
    after = now_ms()

    assert response.status_code == 200
    replaced = response.json()
    assert before <= replaced["lastEditedTime"] <= after
    assert replaced == created | {"name": "Beach bag", "lastEditedTime": replaced["lastEditedTime"]}
    assert (await get_item(api, token, item_id)).json() == replaced
    assert await list_items(api, token) == [replaced]


async def test_put_normalizes_the_item_as_the_frontend_did(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    item_id = new_id()
    container_id = new_id()

    response = await put_item(
        api,
        token,
        item_id,
        ITEM
        | {
            "isPresent": True,
            "purchasePrice": 12,
            "annualUpkeep": 2.5,
            "annualUsageFrequency": 7.004,
            "usageFrequencyInput": {"mode": "seasonal", "months": [-3, 7] + [0] * 10},
            "storedIn": f"  {container_id}\n",
            "volumeEstimate": ITEM["volumeEstimate"] | {"confidence": 1.5},
        },
    )

    assert response.status_code == 201
    item = response.json()
    # A present costs nothing.
    assert item["purchasePrice"] == 0
    # Math.round() rounds halves up.
    assert item["annualUpkeep"] == 3
    assert item["annualUsageFrequency"] == 7
    assert item["usageFrequencyInput"] == {"mode": "seasonal", "months": [0, 7] + [0] * 10}
    assert item["storedIn"] == container_id
    assert item["volumeEstimate"]["confidence"] == 0.5
    # An item cannot hold itself.
    replaced = await put_item(api, token, item_id, ITEM | {"storedIn": item_id})
    assert replaced.json()["storedIn"] == ""


async def test_list_is_ordered_by_id(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    ids = [f"{digit}0000000-0000-4000-8000-000000000000" for digit in "c1fa"]
    for item_id in ids:
        await put_item(api, token, item_id, ITEM)

    assert [item["id"] for item in await list_items(api, token)] == sorted(ids)


async def test_delete_removes_the_item_and_empties_the_stored_in_of_its_contents(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    box, book, lamp = new_id(), new_id(), new_id()
    await put_item(api, token, box, ITEM | {"isContainer": True})
    stored_book = (await put_item(api, token, book, ITEM | {"storedIn": box})).json()
    other_container = new_id()
    stored_lamp = (await put_item(api, token, lamp, ITEM | {"storedIn": other_container})).json()

    response = await api.delete(f"/api/items/{box}", headers=bearer(token))

    assert response.status_code == 204
    assert response.content == b""
    assert (await get_item(api, token, box)).json() == NOT_FOUND
    items = {item["id"]: item for item in await list_items(api, token)}
    # As in the frontend, emptying storedIn does not count as an edit.
    assert items == {book: stored_book | {"storedIn": ""}, lamp: stored_lamp}


async def test_delete_of_a_missing_item_succeeds(api: httpx.AsyncClient) -> None:
    token = await create_account(api)

    response = await api.delete(f"/api/items/{new_id()}", headers=bearer(token))

    assert response.status_code == 204


async def test_missing_item_is_not_found(api: httpx.AsyncClient) -> None:
    token = await create_account(api)

    response = await get_item(api, token, new_id())

    assert response.status_code == 404
    assert response.json() == NOT_FOUND


async def test_accounts_cannot_reach_each_others_items(api: httpx.AsyncClient) -> None:
    owner, other = await create_account(api), await create_account(api)
    box, book = new_id(), new_id()
    await put_item(api, owner, box, ITEM | {"isContainer": True})
    owners_book = (await put_item(api, owner, book, ITEM | {"storedIn": box})).json()

    # Another account's item gets the same answer as a missing one.
    read = await get_item(api, other, book)
    assert read.status_code == 404
    assert read.json() == NOT_FOUND
    assert await list_items(api, other) == []
    # The same ID makes an item of the other account's own.
    created = await put_item(api, other, book, ITEM | {"name": "Other book"})
    assert created.status_code == 201
    assert (await api.delete(f"/api/items/{box}", headers=bearer(other))).status_code == 204
    assert (await api.delete(f"/api/items/{book}", headers=bearer(other))).status_code == 204

    assert await list_items(api, other) == []
    owners_items = {item["id"]: item for item in await list_items(api, owner)}
    assert set(owners_items) == {box, book}
    assert owners_items[book] == owners_book


async def test_me_counts_the_accounts_items(api: httpx.AsyncClient) -> None:
    owner, other = await create_account(api), await create_account(api)
    for _ in range(2):
        await put_item(api, owner, new_id(), ITEM)

    async def item_count(token: str) -> int:
        return (await api.get("/api/accounts/me", headers=bearer(token))).json()["itemCount"]

    assert await item_count(owner) == 2
    assert await item_count(other) == 0


async def test_put_accepts_values_at_the_limits(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    item = ITEM | {
        "name": "n" * 200,
        "description": "d" * 2_000,
        "longDescription": "l" * 20_000,
        "color": "c" * 100,
        "material": "m" * 100,
        "storedIn": "s" * 100,
        "tags": ["t" * 100] * 50,
        "purchaseDate": 2**53 - 1,
    }

    response = await put_item(api, token, new_id(), item)

    assert response.status_code == 201
    saved = response.json()
    assert {key: saved[key] for key in item} == item


def seasonal(months: list[object]) -> dict[str, object]:
    return {"mode": "seasonal", "months": months}


INVALID_ITEMS: dict[str, dict[str, Any]] = {
    "unknown_field": ITEM | {"thumbnail": None},
    "missing_field": without(ITEM, "name"),
    "null_text": ITEM | {"description": None},
    "text_as_number": ITEM | {"weight": "0.3"},
    "boolean_as_number": ITEM | {"purchasePrice": True},
    "number_as_boolean": ITEM | {"isPresent": 1},
    "fraction_as_integer": ITEM | {"purchaseDate": 1.5},
    "unsafe_integer": ITEM | {"purchaseDate": 2**53},
    "not_a_number": ITEM | {"weight": math.nan},
    "infinity": ITEM | {"annualUpkeep": math.inf},
    "unknown_category": ITEM | {"category": "toys"},
    "unknown_size": ITEM | {"size": "XXL"},
    "unknown_orientation": ITEM | {"orientation": "upside-down"},
    "unknown_purchase_date_input": ITEM | {"purchaseDateInput": "soon"},
    "unknown_compressibility": ITEM
    | {"volumeEstimate": ITEM["volumeEstimate"] | {"compressibility": "some"}},
    "text_as_dimension": ITEM
    | {
        "volumeEstimate": ITEM["volumeEstimate"]
        | {"dimensionsCm": ITEM["volumeEstimate"]["dimensionsCm"] | {"width": "38"}}
    },
    "text_as_confidence": ITEM | {"volumeEstimate": ITEM["volumeEstimate"] | {"confidence": "0.7"}},
    "unknown_usage_mode": ITEM | {"usageFrequencyInput": {"mode": "weekly"}},
    "eleven_months": ITEM | {"usageFrequencyInput": seasonal([7] * 11)},
    "text_as_month": ITEM | {"usageFrequencyInput": seasonal(["7"] * 12)},
    "long_name": ITEM | {"name": "n" * 201},
    "long_description": ITEM | {"description": "d" * 2_001},
    "long_long_description": ITEM | {"longDescription": "l" * 20_001},
    "long_color": ITEM | {"color": "c" * 101},
    "long_material": ITEM | {"material": "m" * 101},
    "long_stored_in": ITEM | {"storedIn": "s" * 101},
    "too_many_tags": ITEM | {"tags": ["tag"] * 51},
    "long_tag": ITEM | {"tags": ["t" * 101]},
    # Postgres cannot store either, and JSON can escape both.
    "nul": ITEM | {"name": "Tote\x00bag"},
    "unpaired_surrogate": ITEM | {"tags": ["tote \ud83d"]},
    "invalid_snapshot": ITEM | {"detected": snapshot(ITEM) | {"size": "XXL"}},
    "text_in_snapshot": ITEM | {"detected": snapshot(ITEM) | {"weight": "0.3"}},
    "incomplete_snapshot": ITEM | {"detected": without(snapshot(ITEM), "name")},
}


@pytest.mark.parametrize("case", INVALID_ITEMS)
async def test_put_rejects_an_invalid_item(api: httpx.AsyncClient, case: str) -> None:
    token = await create_account(api)

    response = await put_item(api, token, new_id(), INVALID_ITEMS[case])

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"
    assert await list_items(api, token) == []


async def test_invalid_json_and_item_ids_are_rejected(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    malformed = await api.put(
        f"/api/items/{new_id()}",
        content=b'{"name": ',
        headers={"Content-Type": "application/json", **bearer(token)},
    )
    responses = [
        malformed,
        await put_item(api, token, "not-an-id", ITEM),
        await get_item(api, token, "not-an-id"),
        await api.delete("/api/items/not-an-id", headers=bearer(token)),
    ]

    for response in responses:
        assert response.status_code == 400, response.request.method
        assert response.json()["error"]["code"] == "invalid_request"
    assert await list_items(api, token) == []
