"""The item API: saving, reading and deleting items, validation, and isolation
between accounts."""

import math
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from app.schemas import unix_ms
from tests.conftest import bearer, create_account
from tests.items import ITEM, get_item, list_items, new_id, put_item

pytestmark = pytest.mark.anyio

NOT_FOUND = {
    "error": {"code": "not_found", "message": "No item has this ID.", "details": None},
    "usage": None,
}


def now_ms() -> int:
    return unix_ms(datetime.now(UTC))


def without(item: dict[str, Any], key: str) -> dict[str, Any]:
    return {name: value for name, value in item.items() if name != key}


async def test_put_creates_an_item_that_the_other_routes_return(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    item_id = new_id()

    before = now_ms()
    response = await put_item(api, token, item_id, ITEM)
    after = now_ms()

    assert response.status_code == 201
    item = response.json()
    assert before <= item["creationTime"] <= after
    assert item == ITEM | {
        "id": item_id,
        "creationTime": item["creationTime"],
        "lastEditedTime": item["creationTime"],
        "thumbnail": None,
    }
    read = await get_item(api, token, item_id)
    assert read.status_code == 200
    assert read.json() == item
    assert await list_items(api, token) == [item]


async def test_put_replaces_an_item_but_keeps_its_creation_time(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    item_id = new_id()
    created = (await put_item(api, token, item_id, ITEM)).json()

    before = now_ms()
    response = await put_item(api, token, item_id, ITEM | {"name": "Beach bag"})
    after = now_ms()

    assert response.status_code == 200
    replaced = response.json()
    assert before <= replaced["lastEditedTime"] <= after
    assert replaced == created | {"name": "Beach bag", "lastEditedTime": replaced["lastEditedTime"]}
    assert (await get_item(api, token, item_id)).json() == replaced
    assert await list_items(api, token) == [replaced]


async def test_put_stores_the_numbers_as_sent(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    numbers = {
        "purchasePrice": 12.99,
        "annualUpkeep": 2.5,
        "annualUsageFrequency": 182.63,
        "weight": 0.35,
        "storedIn": new_id(),
    }

    response = await put_item(api, token, new_id(), ITEM | numbers)

    assert response.status_code == 201
    assert {key: response.json()[key] for key in numbers} == numbers


async def test_an_item_cannot_hold_itself(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    item_id = new_id()

    response = await put_item(api, token, item_id, ITEM | {"storedIn": item_id})

    assert response.status_code == 400
    assert response.json()["error"] == {
        "code": "invalid_request",
        "message": "body.storedIn: An item cannot hold itself",
        "details": [
            {
                "field": "body.storedIn",
                "code": "stored_in_self",
                "message": "An item cannot hold itself",
            }
        ],
    }
    assert await list_items(api, token) == []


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
        "color": "c" * 100,
        "material": "m" * 100,
        "tags": ["t" * 100] * 50,
        "purchaseDate": 2**53 - 1,
    }

    response = await put_item(api, token, new_id(), item)

    assert response.status_code == 201
    saved = response.json()
    assert {key: saved[key] for key in item} == item


VOLUME = ITEM["volumeEstimate"]
# Each invalid item with the field and the code of the failed rule that the error details name
INVALID_ITEMS: dict[str, tuple[dict[str, Any], str, str]] = {
    "unknown_field": (ITEM | {"thumbnail": None}, "body.thumbnail", "extra_forbidden"),
    "missing_field": (without(ITEM, "name"), "body.name", "missing"),
    "null_text": (ITEM | {"description": None}, "body.description", "string_type"),
    "text_as_number": (ITEM | {"weight": "0.3"}, "body.weight", "float_type"),
    "boolean_as_number": (ITEM | {"purchasePrice": True}, "body.purchasePrice", "float_type"),
    "number_as_boolean": (ITEM | {"isContainer": 1}, "body.isContainer", "bool_type"),
    "fraction_as_integer": (ITEM | {"purchaseDate": 1.5}, "body.purchaseDate", "int_type"),
    "unsafe_integer": (ITEM | {"purchaseDate": 2**53}, "body.purchaseDate", "less_than_equal"),
    "not_a_number": (ITEM | {"weight": math.nan}, "body.weight", "finite_number"),
    "infinity": (ITEM | {"annualUpkeep": math.inf}, "body.annualUpkeep", "finite_number"),
    "unknown_category": (ITEM | {"category": "toys"}, "body.category", "literal_error"),
    "unknown_size": (ITEM | {"size": "XXL"}, "body.size", "literal_error"),
    "unknown_purchase_date_input": (
        ITEM | {"purchaseDateInput": "soon"},
        "body.purchaseDateInput",
        "literal_error",
    ),
    "unknown_compressibility": (
        ITEM | {"volumeEstimate": VOLUME | {"compressibility": "some"}},
        "body.volumeEstimate.compressibility",
        "literal_error",
    ),
    "text_as_dimension": (
        ITEM
        | {"volumeEstimate": VOLUME | {"dimensionsCm": VOLUME["dimensionsCm"] | {"width": "38"}}},
        "body.volumeEstimate.dimensionsCm.width",
        "float_type",
    ),
    "text_as_confidence": (
        ITEM | {"volumeEstimate": VOLUME | {"confidence": "0.7"}},
        "body.volumeEstimate.confidence",
        "float_type",
    ),
    "long_name": (ITEM | {"name": "n" * 201}, "body.name", "string_too_long"),
    "long_description": (
        ITEM | {"description": "d" * 2_001},
        "body.description",
        "string_too_long",
    ),
    "long_color": (ITEM | {"color": "c" * 101}, "body.color", "string_too_long"),
    "long_material": (ITEM | {"material": "m" * 101}, "body.material", "string_too_long"),
    "too_many_tags": (ITEM | {"tags": ["tag"] * 51}, "body.tags", "too_long"),
    "long_tag": (ITEM | {"tags": ["t" * 101]}, "body.tags.0", "string_too_long"),
    # Postgres cannot store either, and JSON can escape both.
    "nul": (ITEM | {"name": "Tote\x00bag"}, "body.name", "nul_character"),
    "unpaired_surrogate": (ITEM | {"tags": ["tote \ud83d"]}, "body.tags.0", "unpaired_surrogate"),
    # Until 2026-09-27, the server normalized these as the frontend once did.
    "negative_price": (ITEM | {"purchasePrice": -12}, "body.purchasePrice", "greater_than_equal"),
    "negative_upkeep": (ITEM | {"annualUpkeep": -1}, "body.annualUpkeep", "greater_than_equal"),
    "unknown_usage_frequency": (
        ITEM | {"annualUsageFrequency": 7.004},
        "body.annualUsageFrequency",
        "unknown_usage_frequency",
    ),
    "negative_weight": (ITEM | {"weight": -0.3}, "body.weight", "greater_than_equal"),
    "negative_dimension": (
        ITEM
        | {"volumeEstimate": VOLUME | {"dimensionsCm": VOLUME["dimensionsCm"] | {"depth": -2}}},
        "body.volumeEstimate.dimensionsCm.depth",
        "greater_than_equal",
    ),
    "confidence_over_one": (
        ITEM | {"volumeEstimate": VOLUME | {"confidence": 1.5}},
        "body.volumeEstimate.confidence",
        "less_than_equal",
    ),
    "stored_in_with_spaces": (
        ITEM | {"storedIn": f"  {new_id()}\n"},
        "body.storedIn",
        "string_pattern_mismatch",
    ),
    "stored_in_not_an_id": (
        ITEM | {"storedIn": "toolbox"},
        "body.storedIn",
        "string_pattern_mismatch",
    ),
}


@pytest.mark.parametrize("case", INVALID_ITEMS)
async def test_put_rejects_an_invalid_item(api: httpx.AsyncClient, case: str) -> None:
    token = await create_account(api)
    item, field, code = INVALID_ITEMS[case]

    response = await put_item(api, token, new_id(), item)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "invalid_request"
    assert [(detail["field"], detail["code"]) for detail in error["details"]] == [(field, code)]
    assert await list_items(api, token) == []


async def test_the_error_details_name_every_problem(api: httpx.AsyncClient) -> None:
    token = await create_account(api)

    response = await put_item(api, token, new_id(), without(ITEM | {"weight": "0.3"}, "name"))

    assert response.status_code == 400
    assert response.json()["error"] == {
        "code": "invalid_request",
        "message": "body.name: Field required; body.weight: Input should be a valid number",
        "details": [
            {"field": "body.name", "code": "missing", "message": "Field required"},
            {
                "field": "body.weight",
                "code": "float_type",
                "message": "Input should be a valid number",
            },
        ],
    }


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

    for response, code in zip(responses, ["json_invalid", *["uuid_parsing"] * 3], strict=True):
        assert response.status_code == 400, response.request.method
        assert response.json()["error"]["code"] == "invalid_request"
        assert [detail["code"] for detail in response.json()["error"]["details"]] == [code]
    assert await list_items(api, token) == []
