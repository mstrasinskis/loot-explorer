"""The trials of decluttering on the test database: the list, the three actions, the rules
of a trial's start and of its last day, the note that "needed" writes, the account scope, and
the trial in the discovery's input."""

import io
import json
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.accounts.tokens import hash_token
from app.catalog.fields import MAX_NOTES_PER_ITEM
from app.decluttering.schemas import MAX_NEED_LENGTH
from app.decluttering.trials import MAX_TRIAL_DAYS, TrialProblem, start_trial
from app.models import Account, Trial
from tests.conftest import bearer, create_account, joined_session
from tests.helpers import OPENROUTER_URL, completion
from tests.items import ITEM, get_item, new_id, note, put_item

pytestmark = pytest.mark.anyio

PATH = "/api/decluttering/trials"
NOT_FOUND = {
    "error": {"code": "not_found", "message": "No active trial has this ID.", "details": None},
    "usage": None,
}
# Each action with a valid body
ACTIONS = (
    ("needed", {"what": "the camping weekend"}),
    ("extend", {"endsOn": None}),
    ("end", {"outcome": "keep"}),
)


def today() -> date:
    return datetime.now(UTC).date()


def day(days_ahead: int) -> str:
    return (today() + timedelta(days=days_ahead)).isoformat()


def now_ms() -> int:
    return time.time_ns() // 1_000_000


def actions() -> list[tuple[str, dict[str, Any]]]:
    return [
        (action, {**body, "endsOn": day(3)} if "endsOn" in body else body)
        for action, body in ACTIONS
    ]


async def account_id_of(db_connection: AsyncConnection, token: str) -> uuid.UUID:
    account_id = await db_connection.scalar(
        select(Account.id).where(Account.token_hash == hash_token(token))
    )
    assert account_id is not None
    return account_id


async def add_item(api: httpx.AsyncClient, token: str, name: str, **fields: Any) -> str:
    item_id = new_id()
    item = {**ITEM, "name": name, **fields}
    assert (await put_item(api, token, item_id, item)).status_code == 201
    return item_id


async def start(
    db_connection: AsyncConnection,
    account_id: uuid.UUID,
    item_id: str,
    days: int = 14,
    substitutes: str = "the backpack",
) -> str:
    """A trial as a decluttering session starts one, through the service."""
    async with joined_session(db_connection) as session:
        trial = await start_trial(
            session, account_id, uuid.UUID(item_id), days, substitutes, datetime.now(UTC)
        )
        await session.commit()
        return str(trial.id)


async def trial_rows(db_connection: AsyncConnection) -> list[tuple[str | None, bool]]:
    """Each trial's outcome and whether it has ended, the oldest first."""
    rows = await db_connection.execute(
        select(Trial.outcome, Trial.ended_at).order_by(Trial.started_at, Trial.id)
    )
    return [(outcome, ended_at is not None) for outcome, ended_at in rows]


async def listed_ids(api: httpx.AsyncClient, token: str) -> list[str]:
    response = await api.get(PATH, headers=bearer(token))
    assert response.status_code == 200
    return [trial["id"] for trial in response.json()["trials"]]


def problems(response: httpx.Response) -> list[tuple[str, str]]:
    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "invalid_request"
    return [(problem["field"], problem["code"]) for problem in response.json()["error"]["details"]]


async def test_the_list_holds_the_active_trials_with_their_items_the_one_that_ends_first_on_top(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    account_id = await account_id_of(db_connection, token)
    duffel = await add_item(api, token, "Gray weekender duffel")
    kettle = await add_item(api, token, "Enamel stovetop kettle", category="kitchen")
    photo = io.BytesIO()
    Image.new("RGB", (4, 4), "teal").save(photo, "JPEG")
    files = {"image": ("photo", photo.getvalue(), "image/jpeg")}
    response = await api.put(f"/api/items/{kettle}/photo", files=files, headers=bearer(token))
    assert response.status_code == 200
    before = now_ms()
    duffel_trial = await start(db_connection, account_id, duffel, days=14)
    kettle_trial = await start(db_connection, account_id, kettle, days=7, substitutes="")

    response = await api.get(PATH, headers=bearer(token))

    assert response.status_code == 200
    [first, second] = response.json()["trials"]
    assert first == {
        "id": kettle_trial,
        "itemId": kettle,
        "itemName": "Enamel stovetop kettle",
        "itemThumbnail": first["itemThumbnail"],
        "startedAt": first["startedAt"],
        "endsOn": day(7),
        "substitutes": "",
    }
    assert first["itemThumbnail"].startswith("data:image/jpeg;base64,")
    assert before <= first["startedAt"] <= now_ms()
    assert (second["id"], second["itemId"], second["itemThumbnail"]) == (duffel_trial, duffel, None)
    assert (second["endsOn"], second["substitutes"]) == (day(14), "the backpack")
    # Another account sees none of them.
    assert await listed_ids(api, await create_account(api)) == []


async def test_a_trial_needs_the_accounts_item_a_day_to_a_year_and_no_other_trial_of_the_item(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token, other = await create_account(api), await create_account(api)
    account_id = await account_id_of(db_connection, token)
    other_id = await account_id_of(db_connection, other)
    item_id = uuid.UUID(await add_item(api, token, "Gray weekender duffel"))
    now = datetime.now(UTC)

    async with joined_session(db_connection) as session:
        for days in (0, MAX_TRIAL_DAYS + 1):
            with pytest.raises(TrialProblem, match="A trial runs 1 to 365 days"):
                await start_trial(session, account_id, item_id, days, "", now)
        with pytest.raises(TrialProblem, match="No item has this ID"):
            await start_trial(session, other_id, item_id, 7, "", now)
        trial = await start_trial(session, account_id, item_id, MAX_TRIAL_DAYS, "", now)
        with pytest.raises(TrialProblem, match="Gray weekender duffel is in a trial already"):
            await start_trial(session, account_id, item_id, 7, "", now)
        await session.commit()

    assert trial.ends_on == today() + timedelta(days=MAX_TRIAL_DAYS)
    assert await listed_ids(api, token) == [str(trial.id)]


async def test_needed_writes_a_note_on_the_item_and_embeds_it_again(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    token = await create_account(api)
    item_id = await add_item(api, token, "Gray weekender duffel")
    trial_id = await start(db_connection, await account_id_of(db_connection, token), item_id)
    edited_before = (await get_item(api, token, item_id)).json()["lastEditedTime"]
    body = {"what": "the camping weekend"}

    response = await api.post(f"{PATH}/{trial_id}/needed", json=body, headers=bearer(token))

    assert response.status_code == 200
    assert (response.json()["id"], response.json()["endsOn"]) == (trial_id, day(14))
    item = (await get_item(api, token, item_id)).json()
    text = f"Needed during the trial on {today().isoformat()}: the camping weekend"
    assert [(n["text"], n["source"], n["relatedItemId"]) for n in item["notes"]] == [
        (ITEM["notes"][0]["text"], "recognition", None),
        (text, "user", None),
    ]
    assert item["lastEditedTime"] >= edited_before
    assert text in json.loads(embeddings_route.calls.last.request.content)["input"][0]
    # The same words on the same day add no second note.
    response = await api.post(f"{PATH}/{trial_id}/needed", json=body, headers=bearer(token))
    assert response.status_code == 200
    assert len((await get_item(api, token, item_id)).json()["notes"]) == 2
    # The trial is still running.
    assert await listed_ids(api, token) == [trial_id]


async def test_needed_checks_its_words_and_the_items_room_for_a_note(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    item_id = await add_item(api, token, "Gray weekender duffel")
    trial_id = await start(db_connection, await account_id_of(db_connection, token), item_id)

    for what, code in (
        ("", "blank_note"),
        ("  ", "blank_note"),
        ("x" * (MAX_NEED_LENGTH + 1), "string_too_long"),
    ):
        response = await api.post(
            f"{PATH}/{trial_id}/needed", json={"what": what}, headers=bearer(token)
        )
        assert problems(response) == [("body.what", code)], what[:10]
    # An item with its limit of notes has no room for the note.
    notes = [note(f"Note {number}") for number in range(MAX_NOTES_PER_ITEM)]
    full = {**ITEM, "name": "Gray weekender duffel", "notes": notes}
    assert (await put_item(api, token, item_id, full)).status_code == 200
    response = await api.post(
        f"{PATH}/{trial_id}/needed", json={"what": "the camping weekend"}, headers=bearer(token)
    )
    assert problems(response) == [("body.what", "too_many_notes")]
    assert response.json()["error"]["details"][0]["message"] == "The item has 30 notes already"
    assert len((await get_item(api, token, item_id)).json()["notes"]) == MAX_NOTES_PER_ITEM


async def test_extend_moves_the_last_day_to_one_after_today_within_a_year(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    item_id = await add_item(api, token, "Gray weekender duffel")
    trial_id = await start(db_connection, await account_id_of(db_connection, token), item_id)

    response = await api.post(
        f"{PATH}/{trial_id}/extend", json={"endsOn": day(30)}, headers=bearer(token)
    )

    assert response.status_code == 200
    assert response.json()["endsOn"] == day(30)
    assert (await api.get(PATH, headers=bearer(token))).json()["trials"][0]["endsOn"] == day(30)
    for ends_on, code in (
        (day(0), "trial_end_not_ahead"),
        (day(-1), "trial_end_not_ahead"),
        (day(MAX_TRIAL_DAYS + 1), "trial_too_long"),
        ("2026-13-01", "invalid_date"),
        ("tomorrow", "invalid_date"),
        (20260715, "date_type"),
    ):
        response = await api.post(
            f"{PATH}/{trial_id}/extend", json={"endsOn": ends_on}, headers=bearer(token)
        )
        assert problems(response) == [("body.endsOn", code)], ends_on
    assert (await api.get(PATH, headers=bearer(token))).json()["trials"][0]["endsOn"] == day(30)


async def test_end_records_the_outcome_and_leaves_the_item(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    account_id = await account_id_of(db_connection, token)
    item_id = await add_item(api, token, "Gray weekender duffel")
    trial_id = await start(db_connection, account_id, item_id)

    response = await api.post(
        f"{PATH}/{trial_id}/end", json={"outcome": "part"}, headers=bearer(token)
    )

    assert (response.status_code, response.content) == (204, b"")
    assert await listed_ids(api, token) == []
    assert (await get_item(api, token, item_id)).status_code == 200
    assert await trial_rows(db_connection) == [("part", True)]
    # An ended trial takes no action.
    for action, body in actions():
        response = await api.post(f"{PATH}/{trial_id}/{action}", json=body, headers=bearer(token))
        assert (response.status_code, response.json()) == (404, NOT_FOUND), action
    # The item can start a new trial.
    second = await start(db_connection, account_id, item_id, days=3)
    response = await api.post(
        f"{PATH}/{second}/end", json={"outcome": "keep"}, headers=bearer(token)
    )
    assert response.status_code == 204
    assert await trial_rows(db_connection) == [("part", True), ("keep", True)]
    # Only the two outcomes end a trial.
    third = await start(db_connection, account_id, item_id, days=3)
    response = await api.post(
        f"{PATH}/{third}/end", json={"outcome": "sell"}, headers=bearer(token)
    )
    assert problems(response) == [("body.outcome", "literal_error")]
    assert await listed_ids(api, token) == [third]


async def test_a_trial_is_the_accounts_own(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token, other = await create_account(api), await create_account(api)
    item_id = await add_item(api, token, "Gray weekender duffel")
    trial_id = await start(db_connection, await account_id_of(db_connection, token), item_id)

    assert await listed_ids(api, other) == []
    for action, body in actions():
        response = await api.post(f"{PATH}/{trial_id}/{action}", json=body, headers=bearer(other))
        assert (response.status_code, response.json()) == (404, NOT_FOUND), action
    assert await listed_ids(api, token) == [trial_id]
    # A malformed ID is a bad request, not a missing trial.
    response = await api.post(
        f"{PATH}/not-an-id/end", json={"outcome": "keep"}, headers=bearer(token)
    )
    assert response.status_code == 400


async def test_deleting_the_item_takes_its_trial(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    item_id = await add_item(api, token, "Gray weekender duffel")
    await start(db_connection, await account_id_of(db_connection, token), item_id)

    assert (await api.delete(f"/api/items/{item_id}", headers=bearer(token))).status_code == 204

    assert await listed_ids(api, token) == []
    assert await trial_rows(db_connection) == []


async def test_the_discovery_reads_the_active_trials(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    ids = sorted(new_id() for _ in range(2))
    for item_id, name in zip(
        ids, ("Gray weekender duffel", "Olive roll-top backpack"), strict=True
    ):
        assert (await put_item(api, token, item_id, {**ITEM, "name": name})).status_code == 201
    await start(db_connection, await account_id_of(db_connection, token), ids[0], days=21)

    with respx.mock:
        body = completion({"groups": []})
        route = respx.post(OPENROUTER_URL).mock(return_value=httpx.Response(200, json=body))
        response = await api.post("/api/decluttering/analysis", headers=bearer(token))

    assert response.status_code == 200
    sent = json.loads(route.calls[0].request.content)
    assert sent["messages"][1]["content"].endswith(
        f"# In a trial\n\n- item 1, Gray weekender duffel, until {day(21)}; substitutes: the backpack\n"
    )
