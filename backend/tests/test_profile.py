"""The profile API: the notes about the person, their replacement with the identity rule, their
links to items, validation, and isolation between accounts."""

from datetime import UTC, datetime
from typing import Any

import anyio
import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.catalog.fields import MAX_NOTES_PER_PERSON
from app.catalog.notes import replace_notes
from app.catalog.schemas import NoteInput
from app.models import Account
from tests.conftest import bearer, create_account, db_session
from tests.items import ITEM, new_id, note, put_item
from tests.test_items import now_ms, without

pytestmark = pytest.mark.anyio


async def read_profile(api: httpx.AsyncClient, token: str) -> httpx.Response:
    return await api.get("/api/profile", headers=bearer(token))


async def put_profile(api: httpx.AsyncClient, token: str, body: dict[str, Any]) -> httpx.Response:
    return await api.put("/api/profile", json=body, headers=bearer(token))


async def test_a_new_account_has_no_notes(api: httpx.AsyncClient) -> None:
    token = await create_account(api)

    response = await read_profile(api, token)

    assert response.status_code == 200
    assert response.json() == {"notes": []}


async def test_put_replaces_the_notes_that_get_returns(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    notes = [note("I swim on Mondays", "user"), note("I cycle to work", "user")]

    before = now_ms()
    response = await put_profile(api, token, {"notes": notes})
    after = now_ms()

    assert response.status_code == 200
    saved = response.json()["notes"]
    assert [without(saved_note, "createdAt") for saved_note in saved] == notes
    # Every new note is as old as its save.
    assert len({saved_note["createdAt"] for saved_note in saved}) == 1
    assert before <= saved[0]["createdAt"] <= after
    assert (await read_profile(api, token)).json() == {"notes": saved}


async def test_a_save_keeps_the_notes_it_repeats_and_writes_the_others_anew(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    swims, cycles = note("I swim on Mondays", "user"), note("I cycle to work", "user")
    created = (await put_profile(api, token, {"notes": [swims, cycles]})).json()["notes"]
    # The cycling note comes first now and claims another source, the swimming note is edited,
    # and one note is new.
    notes = [
        cycles | {"source": "decluttering"},
        note("I swim on Tuesdays", "user"),
        note("I keep things for guests", "decluttering"),
    ]

    response = await put_profile(api, token, {"notes": notes})

    assert response.status_code == 200
    replaced = response.json()["notes"]
    # The kept note keeps its source and its time; the others are as old as this save.
    assert replaced[0] == created[1]
    assert [without(saved_note, "createdAt") for saved_note in replaced[1:]] == notes[1:]
    assert replaced[1]["createdAt"] == replaced[2]["createdAt"] >= created[1]["createdAt"]
    assert (await read_profile(api, token)).json() == {"notes": replaced}


async def test_a_note_can_link_to_an_item_of_the_account(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    bike = new_id()
    await put_item(api, token, bike, ITEM | {"name": "Bike"})
    notes = [note("I cycle to work on this bike", "user", bike)]

    response = await put_profile(api, token, {"notes": notes})

    assert response.status_code == 200
    assert [without(saved, "createdAt") for saved in response.json()["notes"]] == notes


async def test_a_note_cannot_link_to_a_missing_item(api: httpx.AsyncClient) -> None:
    owner, other = await create_account(api), await create_account(api)
    others = new_id()
    await put_item(api, other, others, ITEM)
    notes = [
        note("I swim on Mondays", "user"),
        note("Nobody's", "user", new_id()),
        note("Another account's", "user", others),
    ]

    response = await put_profile(api, owner, {"notes": notes})

    assert response.status_code == 400
    assert response.json()["error"] == {
        "code": "invalid_request",
        "message": "body.notes.1.relatedItemId: No item has this ID; "
        "body.notes.2.relatedItemId: No item has this ID",
        "details": [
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
    assert (await read_profile(api, owner)).json() == {"notes": []}


async def test_deleting_an_item_removes_the_notes_that_link_to_it(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    bike = new_id()
    await put_item(api, token, bike, ITEM | {"name": "Bike"})
    notes = [note("I cycle to work", "user"), note("On this bike", "user", bike)]
    saved = (await put_profile(api, token, {"notes": notes})).json()["notes"]

    response = await api.delete(f"/api/items/{bike}", headers=bearer(token))

    assert response.status_code == 204
    assert (await read_profile(api, token)).json() == {"notes": saved[:1]}


async def test_accounts_have_notes_of_their_own(api: httpx.AsyncClient) -> None:
    owner, other = await create_account(api), await create_account(api)
    owners = (await put_profile(api, owner, {"notes": [note("I swim", "user")]})).json()

    assert (await read_profile(api, other)).json() == {"notes": []}
    others = (await put_profile(api, other, {"notes": [note("I climb", "user")]})).json()
    assert (await read_profile(api, owner)).json() == owners
    assert (await read_profile(api, other)).json() == others
    assert owners != others


async def test_put_accepts_a_hundred_notes(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    notes = [note(f"{number:03d}" + "n" * 497, "user") for number in range(100)]

    response = await put_profile(api, token, {"notes": notes})

    assert response.status_code == 200
    assert [without(saved, "createdAt") for saved in response.json()["notes"]] == notes


# Each invalid body with the field and the code of the failed rule that the error details name
INVALID_PROFILES: dict[str, tuple[dict[str, Any], str, str]] = {
    "unknown_field": ({"notes": [], "name": "Max"}, "body.name", "extra_forbidden"),
    "missing_notes": ({}, "body.notes", "missing"),
    "too_many_notes": (
        {"notes": [note(f"Note {number}", "user") for number in range(101)]},
        "body.notes",
        "too_long",
    ),
    "repeated_note": (
        {"notes": [note("I swim", "user"), note("I swim", "decluttering")]},
        "body.notes",
        "duplicate_note",
    ),
    "blank_note": ({"notes": [note(" \n ", "user")]}, "body.notes.0.text", "blank_note"),
    "long_note": ({"notes": [note("n" * 501, "user")]}, "body.notes.0.text", "string_too_long"),
    # The server sets the time.
    "note_with_a_time": (
        {"notes": [note("I swim", "user") | {"createdAt": 0}]},
        "body.notes.0.createdAt",
        "extra_forbidden",
    ),
    "related_item_not_an_id": (
        {"notes": [note("On this bike", "user", "the bike")]},
        "body.notes.0.relatedItemId",
        "uuid_parsing",
    ),
}


@pytest.mark.parametrize("case", INVALID_PROFILES)
async def test_put_rejects_an_invalid_profile(api: httpx.AsyncClient, case: str) -> None:
    token = await create_account(api)
    body, field, code = INVALID_PROFILES[case]

    response = await put_profile(api, token, body)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "invalid_request"
    assert [(detail["field"], detail["code"]) for detail in error["details"]] == [(field, code)]
    assert (await read_profile(api, token)).json() == {"notes": []}


async def test_two_full_lists_saved_at_once_leave_one_of_them(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    lists = [
        [note(f"{name} note {index}", "user") for index in range(MAX_NOTES_PER_PERSON)]
        for name in ("First", "Second")
    ]
    statuses: list[int] = []

    async def save(notes: list[dict[str, Any]]) -> None:
        statuses.append((await put_profile(api, token, {"notes": notes})).status_code)

    async with anyio.create_task_group() as group:
        for notes in lists:
            group.start_soon(save, notes)

    assert statuses == [200, 200]
    stored = [note["text"] for note in (await read_profile(api, token)).json()["notes"]]
    assert stored in [[note["text"] for note in notes] for notes in lists]


async def test_a_save_waits_for_another_and_reads_the_notes_that_it_left(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    response = await put_profile(api, token, {"notes": [note("I swim on Mondays", "user")]})
    assert response.status_code == 200
    account_id = await db_connection.scalar(select(Account.id))
    assert account_id is not None
    now = datetime.now(UTC)

    def notes(*texts: str) -> list[NoteInput]:
        return [NoteInput.model_validate(note(text, "user")) for text in texts]

    async with db_session(db_connection) as first, db_session(db_connection) as second:
        # The first save drops the note and holds its transaction open.
        await replace_notes(first, account_id, None, notes("I cycle to work"), now)

        async def save_second() -> None:
            # It moves the note that the first dropped, and so must read after that commit.
            await replace_notes(second, account_id, None, notes("I run", "I swim on Mondays"), now)
            await second.commit()

        async with anyio.create_task_group() as group:
            group.start_soon(save_second)
            await anyio.sleep(0.2)
            await first.commit()

    stored = (await read_profile(api, token)).json()["notes"]
    assert [note["text"] for note in stored] == ["I run", "I swim on Mondays"]
