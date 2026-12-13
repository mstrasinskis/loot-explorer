"""The item API: saving, reading and deleting items, validation, and isolation
between accounts."""

import math
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.models import Item
from app.schemas import unix_ms
from tests.conftest import bearer, create_account
from tests.items import ITEM, function, get_item, list_items, new_id, note, put_item

pytestmark = pytest.mark.anyio

NOT_FOUND = {
    "error": {
        "code": "not_found",
        "message": "No item has this ID.",
        "details": None,
    },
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
        # A new note is as old as its save.
        "notes": [ITEM["notes"][0] | {"createdAt": item["creationTime"]}],
        "creationTime": item["creationTime"],
        "lastEditedTime": item["creationTime"],
        "photoVersion": None,
        "originalPhotoVersion": None,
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
        "daysBetweenUses": 182.63,
        "storedIn": new_id(),
    }

    response = await put_item(api, token, new_id(), ITEM | numbers)

    assert response.status_code == 201
    assert {key: response.json()[key] for key in numbers} == numbers


async def test_put_stores_the_mark_and_a_save_without_one_clears_it(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    item_id = new_id()

    for mark in ("loved", "in_question", None):
        response = await put_item(api, token, item_id, ITEM | {"mark": mark})

        assert response.json()["mark"] == mark
        assert (await get_item(api, token, item_id)).json()["mark"] == mark
    await put_item(api, token, item_id, ITEM | {"mark": "loved"})

    # A body without the field, as a client older than the mark sends it
    response = await put_item(api, token, item_id, without(ITEM, "mark"))

    assert response.json()["mark"] is None


async def test_an_item_stands_for_one_thing_unless_its_quantity_says_more(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    item_id = new_id()

    response = await put_item(api, token, item_id, ITEM | {"quantity": 999})

    assert response.json()["quantity"] == 999
    assert (await get_item(api, token, item_id)).json()["quantity"] == 999

    # A body without the field, as a client older than the quantity sends it
    response = await put_item(api, token, item_id, without(ITEM, "quantity"))

    assert response.json()["quantity"] == 1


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


async def test_a_note_can_link_to_another_item_of_the_account(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    pump, bike = new_id(), new_id()
    await put_item(api, token, pump, ITEM | {"name": "Bike pump"})
    notes = [*ITEM["notes"], note("The pump for this bike's tires", "user", pump)]

    response = await put_item(api, token, bike, ITEM | {"name": "Bike", "notes": notes})

    assert response.status_code == 201
    assert [without(saved, "createdAt") for saved in response.json()["notes"]] == notes


async def test_a_note_cannot_link_to_the_item_itself_or_to_a_missing_item(
    api: httpx.AsyncClient,
) -> None:
    owner, other = await create_account(api), await create_account(api)
    item_id, others = new_id(), new_id()
    await put_item(api, other, others, ITEM)
    notes = [
        note("Itself", related_item_id=item_id),
        note("Nobody's", related_item_id=new_id()),
        note("Another account's", related_item_id=others),
    ]

    response = await put_item(api, owner, item_id, ITEM | {"notes": notes})

    assert response.status_code == 400
    assert response.json()["error"] == {
        "code": "invalid_request",
        "message": "body.notes.0.relatedItemId: A note cannot link an item to itself; "
        "body.notes.1.relatedItemId: No item has this ID; "
        "body.notes.2.relatedItemId: No item has this ID",
        "details": [
            {
                "field": "body.notes.0.relatedItemId",
                "code": "related_item_self",
                "message": "A note cannot link an item to itself",
            },
            {
                "field": "body.notes.1.relatedItemId",
                "code": "unknown_related_item",
                "message": "No item has this ID",
            },
            {
                "field": "body.notes.2.relatedItemId",
                "code": "unknown_related_item",
                "message": "No item has this ID",
            },
        ],
    }
    assert await list_items(api, owner) == []


async def test_a_save_keeps_the_notes_it_repeats_and_writes_the_others_anew(
    api: httpx.AsyncClient,
) -> None:
    token, item_id = await create_account(api), new_id()
    tote, handles = note("Natural canvas tote"), note("Long handles")
    created = (await put_item(api, token, item_id, ITEM | {"notes": [tote, handles]})).json()
    # The handles note comes first now and claims another source, the tote note is edited, and
    # one note is new.
    notes = [
        handles | {"source": "user"},
        note("Natural canvas tote, washed once", "user"),
        note("Goes to the market on Saturdays", "decluttering"),
    ]

    response = await put_item(api, token, item_id, ITEM | {"notes": notes})

    assert response.status_code == 200
    replaced = response.json()
    # The kept note keeps its source and its time; the others are as old as this save.
    assert replaced["notes"] == [
        created["notes"][1],
        notes[1] | {"createdAt": replaced["lastEditedTime"]},
        notes[2] | {"createdAt": replaced["lastEditedTime"]},
    ]
    assert replaced["lastEditedTime"] > created["notes"][1]["createdAt"] or (
        replaced["lastEditedTime"] == created["notes"][1]["createdAt"]
    )
    assert (await get_item(api, token, item_id)).json() == replaced


async def test_a_save_keeps_the_functions_it_repeats_and_writes_the_others_anew(
    api: httpx.AsyncClient,
) -> None:
    token, item_id = await create_account(api), new_id()
    carries, holds = function("carries groceries"), function("holds a laptop")
    created = (await put_item(api, token, item_id, ITEM | {"functions": [carries, holds]})).json()
    assert created["functions"] == [
        carries | {"createdAt": created["creationTime"]},
        holds | {"createdAt": created["creationTime"]},
    ]
    # The laptop function comes first now and claims another source, the groceries one is
    # edited, and one function is new.
    functions = [
        holds | {"source": "user"},
        function("carries groceries home", "user"),
        function("hangs on a hook", "refresh"),
    ]

    response = await put_item(api, token, item_id, ITEM | {"functions": functions})

    assert response.status_code == 200
    replaced = response.json()
    # The kept function keeps its source and its time; the others are as old as this save.
    assert replaced["functions"] == [
        created["functions"][1],
        functions[1] | {"createdAt": replaced["lastEditedTime"]},
        functions[2] | {"createdAt": replaced["lastEditedTime"]},
    ]
    assert (await get_item(api, token, item_id)).json() == replaced


async def test_list_is_ordered_by_id(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    ids = [f"{digit}0000000-0000-4000-8000-000000000000" for digit in "c1fa"]
    for item_id in ids:
        await put_item(api, token, item_id, ITEM)

    assert [item["id"] for item in await list_items(api, token)] == sorted(ids)


async def test_the_items_are_numbered_in_the_order_of_their_creation(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    """The number, which the models name an item by, counts up per account, a replace keeps
    it, and a deleted item's number is never given again."""
    token = await create_account(api)
    first, second, third, fourth = (new_id() for _ in range(4))
    for item_id in (first, second, third):
        assert (await put_item(api, token, item_id, ITEM)).status_code == 201
    assert (await put_item(api, token, first, ITEM | {"name": "Renamed"})).status_code == 200
    assert (await api.delete(f"/api/items/{third}", headers=bearer(token))).status_code == 204
    assert (await put_item(api, token, fourth, ITEM)).status_code == 201
    other = await create_account(api)
    others = new_id()
    assert (await put_item(api, other, others, ITEM)).status_code == 201

    rows = await db_connection.execute(select(Item.id, Item.number).order_by(Item.creation_time))

    assert [(str(item_id), number) for item_id, number in rows] == [
        (first, 1),
        (second, 2),
        (fourth, 4),
        (others, 1),
    ]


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


async def test_delete_removes_the_notes_that_link_to_the_item(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    pump, bike = new_id(), new_id()
    await put_item(api, token, pump, ITEM | {"name": "Bike pump"})
    link = note("The pump for this bike's tires", "user", pump)
    stored_bike = (
        await put_item(api, token, bike, ITEM | {"notes": [*ITEM["notes"], link]})
    ).json()

    response = await api.delete(f"/api/items/{pump}", headers=bearer(token))

    assert response.status_code == 204
    # As with storedIn, losing the link does not count as an edit.
    bike_now = (await get_item(api, token, bike)).json()
    assert bike_now == stored_bike | {"notes": stored_bike["notes"][:1]}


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
        "notes": [note(f"{number:02d}" + "n" * 498) for number in range(30)],
        "functions": [function(f"{number:02d}" + "f" * 98) for number in range(10)],
        "colors": ["navy", "white", "rose gold"],
        "purchaseDate": 2**53 - 1,
    }

    response = await put_item(api, token, new_id(), item)

    assert response.status_code == 201
    saved = response.json()
    lists = {"notes", "functions"}
    assert {key: saved[key] for key in item if key not in lists} == {
        key: value for key, value in item.items() if key not in lists
    }
    assert [without(saved_note, "createdAt") for saved_note in saved["notes"]] == item["notes"]
    assert [without(saved, "createdAt") for saved in saved["functions"]] == item["functions"]


# Each invalid item with the field and the code of the failed rule that the error details name
INVALID_ITEMS: dict[str, tuple[dict[str, Any], str, str]] = {
    "unknown_field": (ITEM | {"photoVersion": None}, "body.photoVersion", "extra_forbidden"),
    "missing_field": (without(ITEM, "name"), "body.name", "missing"),
    "null_text": (ITEM | {"name": None}, "body.name", "string_type"),
    "text_as_number": (ITEM | {"purchasePrice": "12"}, "body.purchasePrice", "float_type"),
    "boolean_as_number": (ITEM | {"purchasePrice": True}, "body.purchasePrice", "float_type"),
    "number_as_boolean": (ITEM | {"isContainer": 1}, "body.isContainer", "bool_type"),
    "fraction_as_integer": (ITEM | {"purchaseDate": 1.5}, "body.purchaseDate", "int_type"),
    "unsafe_integer": (ITEM | {"purchaseDate": 2**53}, "body.purchaseDate", "less_than_equal"),
    "not_a_number": (ITEM | {"purchasePrice": math.nan}, "body.purchasePrice", "finite_number"),
    "infinity": (ITEM | {"annualUpkeep": math.inf}, "body.annualUpkeep", "finite_number"),
    "unknown_category": (ITEM | {"category": "toys"}, "body.category", "literal_error"),
    "unknown_mark": (ITEM | {"mark": "hated"}, "body.mark", "literal_error"),
    "no_quantity": (ITEM | {"quantity": 0}, "body.quantity", "greater_than_equal"),
    "too_large_quantity": (ITEM | {"quantity": 1000}, "body.quantity", "less_than_equal"),
    "fraction_as_quantity": (ITEM | {"quantity": 2.5}, "body.quantity", "int_type"),
    "null_quantity": (ITEM | {"quantity": None}, "body.quantity", "int_type"),
    "long_name": (ITEM | {"name": "n" * 201}, "body.name", "string_too_long"),
    "unknown_color": (ITEM | {"colors": ["chartreuse"]}, "body.colors.0", "literal_error"),
    "no_color": (ITEM | {"colors": []}, "body.colors", "too_short"),
    "too_many_colors": (
        ITEM | {"colors": ["red", "green", "blue", "white"]},
        "body.colors",
        "too_long",
    ),
    "repeated_color": (ITEM | {"colors": ["red", "red"]}, "body.colors", "duplicate_color"),
    "too_many_notes": (
        ITEM | {"notes": [note(f"Note {number}") for number in range(31)]},
        "body.notes",
        "too_long",
    ),
    "note_as_text": (
        ITEM | {"notes": ["Canvas tote"]},
        "body.notes.0",
        "model_attributes_type",
    ),
    "note_without_source": (
        ITEM | {"notes": [without(note("Canvas tote"), "source")]},
        "body.notes.0.source",
        "missing",
    ),
    "unknown_note_source": (
        ITEM | {"notes": [note("Canvas tote", source="model")]},
        "body.notes.0.source",
        "literal_error",
    ),
    # The server sets the time.
    "note_with_a_time": (
        ITEM | {"notes": [note("Canvas tote") | {"createdAt": 0}]},
        "body.notes.0.createdAt",
        "extra_forbidden",
    ),
    "long_note": (ITEM | {"notes": [note("n" * 501)]}, "body.notes.0.text", "string_too_long"),
    "blank_note": (ITEM | {"notes": [note(" \n ")]}, "body.notes.0.text", "blank_note"),
    "repeated_note": (
        ITEM | {"notes": [note("Canvas tote"), note("Canvas tote", "user")]},
        "body.notes",
        "duplicate_note",
    ),
    "related_item_not_an_id": (
        ITEM | {"notes": [note("Goes with", related_item_id="the pump")]},
        "body.notes.0.relatedItemId",
        "uuid_parsing",
    ),
    # No stored text needs a NUL, UTF-8 cannot encode a lone surrogate, and JSON can escape both.
    "nul": (ITEM | {"name": "Tote\x00bag"}, "body.name", "nul_character"),
    "unpaired_surrogate": (
        ITEM | {"notes": [note("tote \ud83d")]},
        "body.notes.0.text",
        "unpaired_surrogate",
    ),
    "blank_function": (
        ITEM | {"functions": [function(" ")]},
        "body.functions.0.text",
        "blank_function",
    ),
    "function_too_long": (
        ITEM | {"functions": [function("f" * 101)]},
        "body.functions.0.text",
        "string_too_long",
    ),
    "duplicate_function": (
        ITEM | {"functions": [function("carries groceries"), function("carries groceries")]},
        "body.functions",
        "duplicate_function",
    ),
    "too_many_functions": (
        ITEM | {"functions": [function(f"function {number}") for number in range(11)]},
        "body.functions",
        "too_long",
    ),
    "unknown_function_source": (
        ITEM | {"functions": [function("carries groceries", "decluttering")]},
        "body.functions.0.source",
        "literal_error",
    ),
    # Rejected, never normalized: the item API corrects no value.
    "negative_price": (ITEM | {"purchasePrice": -12}, "body.purchasePrice", "greater_than_equal"),
    "negative_upkeep": (ITEM | {"annualUpkeep": -1}, "body.annualUpkeep", "greater_than_equal"),
    "unknown_usage_frequency": (
        ITEM | {"daysBetweenUses": 7.004},
        "body.daysBetweenUses",
        "unknown_usage_frequency",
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

    item = without(ITEM | {"purchasePrice": "12"}, "name")

    response = await put_item(api, token, new_id(), item)

    assert response.status_code == 400
    assert response.json()["error"] == {
        "code": "invalid_request",
        "message": "body.name: Field required; body.purchasePrice: Input should be a valid number",
        "details": [
            {"field": "body.name", "code": "missing", "message": "Field required"},
            {
                "field": "body.purchasePrice",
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
