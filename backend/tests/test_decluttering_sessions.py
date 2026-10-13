"""The decluttering sessions on the test database, with a scripted model: the opening turn with the
snapshot of the group and the usage records, the list and the session, the turns' tools that
write notes and start trials, the tool results the model sees, the replay of the turns, an
exchange stored without its usage, the bodies and the sessions the routes reject, the failed
turns, the log line, the trace, and the account scope."""

import itertools
import json
import logging
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from app.assistant.schemas import MAX_MESSAGE_LENGTH
from app.catalog.fields import MAX_NOTES_PER_ITEM
from app.catalog.handles import handle
from app.config import Settings
from app.decluttering.agent import (
    MODEL_CALL_LIMIT,
    OPENING,
    Candidate,
    Turn,
    get_decluttering_model,
    ground,
)
from app.decluttering.prompts import SESSION_RULES
from app.decluttering.schemas import DeclutteringGroup, Purpose
from app.decluttering.sessions import MAX_REPLAYED_TURNS, create_session
from app.decluttering.trials import start_trial
from app.llm.tracing import Tracing
from app.main import create_app
from app.models import DeclutteringSession, Note, Trial, UsageRecord
from tests.assistant import ScriptedChatModel, scripted, tool_calls
from tests.conftest import bearer, create_account, joined_session, without_accounts
from tests.helpers import CHAT_MODEL, CLIENT_HEADERS, OPENROUTER_URL, completion
from tests.items import ITEM, get_item, new_id, note, put_item
from tests.test_decluttering_api import NAMES, PURPOSE, group
from tests.test_decluttering_trials import account_id_of, start
from tests.tracing import RecordingClient

pytestmark = pytest.mark.anyio

PATH = "/api/decluttering/sessions"
# What one scripted model call bills
BILLED = {
    "model": CHAT_MODEL,
    "promptTokens": 100,
    "completionTokens": 20,
    "totalTokens": 120,
    "costCents": 0.01,
}


@pytest.fixture
def use_model(app: FastAPI) -> Callable[[BaseChatModel], None]:
    """Give the app a model of the test's for the sessions."""

    def use(model: BaseChatModel) -> None:
        app.dependency_overrides[get_decluttering_model] = lambda: model

    return use


def today() -> date:
    return datetime.now(UTC).date()


# The handles of the three bags, which fill_catalog() numbers in the order of NAMES: the model
# cites them, and the API returns their IDs
HANDLES = [handle(number) for number in (1, 2, 3)]
DUFFEL, BACKPACK, SUITCASE = HANDLES


def candidate(item_id: str, *substitute_ids: str, **fields: Any) -> dict[str, Any]:
    """A candidate as the model gives it, with the items by their handles."""
    return {
        "item_id": item_id,
        "why": "The others cover it.",
        "substitute_ids": list(substitute_ids),
        "purchase": None,
        "losses": "A flat bag.",
        "benefit": "Shelf space.",
        "missing_information": None,
        **fields,
    }


def turn(
    reply: str = "The duffel is the first candidate.",
    candidates: list[dict[str, Any]] | None = None,
    question: str | None = None,
) -> AIMessage:
    """A model call that gives the turn."""
    return tool_calls(
        ("Turn", {"reply": reply, "candidates": candidates or [], "question": question})
    )


def returned(candidate: dict[str, Any], ids: list[str]) -> dict[str, Any]:
    """The candidate as the API returns it when nothing is dropped: the items by their IDs,
    `ids` as fill_catalog() gave them."""
    by_handle = dict(zip(HANDLES, ids, strict=True))
    return {
        "itemId": by_handle[candidate["item_id"]],
        "why": candidate["why"],
        "substituteIds": [by_handle[cited] for cited in candidate["substitute_ids"]],
        "purchase": candidate["purchase"],
        "losses": candidate["losses"],
        "benefit": candidate["benefit"],
        "missingInformation": candidate["missing_information"],
    }


async def add_item(api: httpx.AsyncClient, token: str, name: str, **fields: Any) -> str:
    item_id = new_id()
    item = {**ITEM, "name": name, **fields}
    assert (await put_item(api, token, item_id, item)).status_code == 201
    return item_id


async def fill_catalog(api: httpx.AsyncClient, token: str) -> list[str]:
    """The three bags, in the order of their IDs."""
    ids = sorted(new_id() for _ in NAMES)
    for item_id, name in zip(ids, NAMES, strict=True):
        item = {**ITEM, "name": name, "notes": [note(f"Packs for a weekend: {name}.")]}
        assert (await put_item(api, token, item_id, item)).status_code == 201
    return ids


async def analyze(api: httpx.AsyncClient, token: str, *groups: dict[str, Any]) -> None:
    """Store an analysis with `groups`, as the model would propose them, through the route. The
    mocked answer reports no usage, so the analysis leaves no usage record."""
    body = completion({"groups": list(groups)}, usage=None)
    with respx.mock:
        respx.post(OPENROUTER_URL).mock(return_value=httpx.Response(200, json=body))
        response = await api.post("/api/decluttering/analysis", headers=bearer(token))
    assert response.status_code == 200, response.text


async def start_session(api: httpx.AsyncClient, token: str, index: int = 0) -> httpx.Response:
    return await api.post(PATH, json={"groupIndex": index}, headers=bearer(token))


async def send(api: httpx.AsyncClient, token: str, session_id: str, text: str) -> httpx.Response:
    return await api.post(
        f"{PATH}/{session_id}/messages", json={"text": text}, headers=bearer(token)
    )


async def billed_calls(db_connection: AsyncConnection) -> list[tuple[Any, ...]]:
    result = await db_connection.execute(
        select(
            UsageRecord.kind, UsageRecord.model, UsageRecord.total_tokens, UsageRecord.error_code
        ).order_by(UsageRecord.id)
    )
    return [tuple(row) for row in result]


async def session_rows(db_connection: AsyncConnection) -> list[tuple[str, int]]:
    """Each session's status and its number of turns."""
    rows = await db_connection.execute(
        select(DeclutteringSession.status, DeclutteringSession.messages).order_by(
            DeclutteringSession.created_at
        )
    )
    return [(status, len(messages)) for status, messages in rows]


def log_fields(caplog: pytest.LogCaptureFixture, path: str) -> dict[str, Any]:
    lines = [
        json.loads(record.getMessage().removeprefix("request "))
        for record in caplog.records
        if record.name == "app.main"
    ]
    [fields] = [line for line in lines if line["path"] == path]
    return fields


def stored_notes(response: httpx.Response) -> list[dict[str, Any]]:
    """The notes in an item's or the profile's response, without their creation times."""
    assert response.status_code == 200, response.text
    return [
        {key: value for key, value in stored.items() if key != "createdAt"}
        for stored in response.json()["notes"]
    ]


def problems(response: httpx.Response) -> list[tuple[str, str]]:
    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "invalid_request"
    return [(problem["field"], problem["code"]) for problem in response.json()["error"]["details"]]


async def test_a_start_runs_the_opening_turn_on_the_group_and_keeps_the_session(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    duffel, backpack, suitcase = await fill_catalog(api, token)
    await analyze(api, token, group(1, 2), group(2, 3, title="Luggage"))
    ranking = [
        candidate(DUFFEL, BACKPACK, SUITCASE),
        candidate(BACKPACK, DUFFEL, why="The duffel covers it."),
    ]
    model = scripted(turn(candidates=ranking, question="Do you ever take two bags?"))
    use_model(model)

    response = await start_session(api, token)

    assert response.status_code == 201, response.text
    body = response.json()
    session_id = body.pop("id")
    created_at, updated_at = body.pop("createdAt"), body.pop("updatedAt")
    assert body == {
        "status": "open",
        "group": {
            "title": "Two bags for the same trips",
            "purposes": [PURPOSE],
            "why": "Both pack for two nights away.",
            "itemIds": [duffel, backpack],
        },
        "messages": [
            {
                "text": OPENING,
                "turn": {
                    "reply": "The duffel is the first candidate.",
                    "candidates": [
                        returned(cited, [duffel, backpack, suitcase]) for cited in ranking
                    ],
                    "question": "Do you ever take two bags?",
                    "savedNotes": [],
                    "trials": [],
                },
                "usage": BILLED,
            }
        ],
        "usage": BILLED,
    }
    assert created_at <= updated_at
    # The prompt holds the group with its items, the rest of the catalog and the date
    [messages] = model.calls
    assert isinstance(messages[0], SystemMessage)
    prompt = messages[0].text
    assert prompt.startswith(SESSION_RULES)
    assert "# The group\n\n**Two bags for the same trips**\n\n- Purpose: weekend trips\n" in prompt
    assert (
        f"## Its items\n\n- ID {DUFFEL}: Gray weekender duffel (bags; beige; used weekly; "
        f"bought for $12, upkeep $0 a year)\n  - Packs for a weekend: Gray weekender duffel.\n"
        f"- ID {BACKPACK}: Olive roll-top backpack (" in prompt
    )
    assert f"# The rest of the catalog\n\n- ID {SUITCASE}: Navy hard-shell suitcase (" in prompt
    assert prompt.endswith(f"# Active trials\n\nNone.\n\nToday is {today().isoformat()}.\n")
    assert [(type(message), message.text) for message in messages[1:]] == [(HumanMessage, OPENING)]
    assert model.tool_names == ["save_note", "start_trial", "Turn"]
    assert await billed_calls(db_connection) == [("decluttering", CHAT_MODEL, 120, None)]
    # The list and the session show it
    response = await api.get(PATH, headers=bearer(token))
    assert response.status_code == 200
    [listed] = response.json()["sessions"]
    assert listed["id"] == session_id
    assert set(listed) == {"id", "status", "createdAt", "updatedAt", "group"}
    response = await api.get(f"{PATH}/{session_id}", headers=bearer(token))
    assert response.status_code == 200
    assert response.json()["messages"][0]["turn"]["question"] == "Do you ever take two bags?"
    assert "usage" not in response.json()


async def test_a_start_needs_an_analysis_with_the_group(
    api: httpx.AsyncClient, use_model: Callable[[BaseChatModel], None]
) -> None:
    token = await create_account(api)
    model = scripted(turn())
    use_model(model)

    response = await start_session(api, token)

    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "not_found",
        "message": "The account has no analysis yet.",
        "details": None,
    }
    await fill_catalog(api, token)
    await analyze(api, token, group(1, 2))
    response = await start_session(api, token, 1)
    assert problems(response) == [("body.groupIndex", "unknown_group")]
    assert response.json()["error"]["message"] == "body.groupIndex: The analysis has 1 groups"
    for body, code in [
        ({}, "missing"),
        ({"groupIndex": -1}, "greater_than_equal"),
        ({"groupIndex": "0"}, "int_type"),
        ({"groupIndex": 0, "model": "gpt"}, "extra_forbidden"),
    ]:
        response = await api.post(PATH, json=body, headers=bearer(token))
        assert [problem_code for _, problem_code in problems(response)] == [code], body
    assert model.calls == []


async def test_the_tools_write_the_notes_and_the_trial_and_the_turn_reports_them(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    duffel, backpack, suitcase = await fill_catalog(api, token)
    await analyze(api, token, group(1, 2))
    use_model(scripted(turn(question="Do you ever take two bags?")))
    response = await start_session(api, token)
    assert response.status_code == 201, response.text
    session_id = response.json()["id"]
    model = scripted(
        tool_calls(
            ("save_note", {"text": "I never take two bags.", "item_id": None}),
            (
                "save_note",
                {
                    "text": "The backpack stands in for it on weekends.",
                    "item_id": DUFFEL,
                    "related_item_id": BACKPACK,
                },
            ),
            ("start_trial", {"item_id": DUFFEL, "days": 30, "substitute_ids": [BACKPACK]}),
        ),
        turn(
            "Saved, and the trial runs thirty days.",
            # The duffel is in a trial now, so it stands in for nothing.
            [candidate(BACKPACK, DUFFEL)],
        ),
    )
    use_model(model)
    embedded_before = len(embeddings_route.calls)

    response = await send(api, token, session_id, "No, never two bags. Let's try it.")

    assert response.status_code == 200, response.text
    body = response.json()
    [trial] = body.pop("trials")
    trial_id = trial.pop("id")
    assert body == {
        "reply": "Saved, and the trial runs thirty days.",
        "candidates": [returned(candidate(BACKPACK), [duffel, backpack, suitcase])],
        "question": None,
        "savedNotes": [
            {"text": "I never take two bags.", "itemId": None, "relatedItemId": None},
            {
                "text": "The backpack stands in for it on weekends.",
                "itemId": duffel,
                "relatedItemId": backpack,
            },
        ],
        "usage": {
            **BILLED,
            "promptTokens": 200,
            "completionTokens": 40,
            "totalTokens": 240,
            "costCents": 0.02,
        },
    }
    assert trial == {
        "itemId": duffel,
        "endsOn": (today() + timedelta(days=30)).isoformat(),
        "substitutes": "Olive roll-top backpack",
    }
    # The notes are in the catalog, with the source `decluttering`, and the item was embedded again
    assert stored_notes(await get_item(api, token, duffel)) == [
        note("Packs for a weekend: Gray weekender duffel."),
        note("The backpack stands in for it on weekends.", "decluttering", backpack),
    ]
    assert stored_notes(await api.get("/api/profile", headers=bearer(token))) == [
        note("I never take two bags.", "decluttering")
    ]
    [embedding_call] = embeddings_route.calls[embedded_before:]
    assert "The backpack stands in for it on weekends." in embedding_call.request.content.decode()
    # The trial names the session
    row = await db_connection.execute(
        select(Trial.session_id, Trial.substitutes).where(Trial.id == uuid.UUID(trial_id))
    )
    assert row.one() == (uuid.UUID(session_id), "Olive roll-top backpack")
    response = await api.get("/api/decluttering/trials", headers=bearer(token))
    assert [listed["id"] for listed in response.json()["trials"]] == [trial_id]
    # The model saw each tool's result
    results = [json.loads(str(message.content)) for message in model.calls[1][-3:]]
    assert results == [
        {"saved": {"text": "I never take two bags.", "about": "the person", "relatedItem": None}},
        {
            "saved": {
                "text": "The backpack stands in for it on weekends.",
                "about": "Gray weekender duffel",
                "relatedItem": "Olive roll-top backpack",
            }
        },
        {
            "started": {
                "item": "Gray weekender duffel",
                "endsOn": (today() + timedelta(days=30)).isoformat(),
                "substitutes": "Olive roll-top backpack",
            }
        },
    ]
    assert await session_rows(db_connection) == [("open", 2)]
    assert await billed_calls(db_connection) == [("decluttering", CHAT_MODEL, 120, None)] * 3


REFUSED_CALLS: dict[str, tuple[str, dict[str, Any], str]] = {
    "unknown-item": (
        "save_note",
        {"text": "A fact.", "item_id": handle(999)},
        f"item_id: no item of the catalog has the ID {handle(999)}.",
    ),
    "not-an-id": (
        "save_note",
        {"text": "A fact.", "item_id": "the duffel"},
        "item_id must be an item ID, as the catalog lists them.",
    ),
    "miscopied-id": (
        "save_note",
        # The duffel's digits with the backpack's letter
        {"text": "A fact.", "item_id": DUFFEL[:-1] + BACKPACK[-1]},
        "item_id must be an item ID, as the catalog lists them.",
    ),
    "self-link": (
        "save_note",
        {"text": "A fact.", "item_id": DUFFEL, "related_item_id": DUFFEL},
        "related_item_id must be another item than item_id.",
    ),
    "blank-note": (
        "save_note",
        {"text": " "},
        "The note was not saved: A note needs text.",
    ),
    "long-note": (
        "save_note",
        {"text": "x" * 501, "item_id": DUFFEL},
        "The note was not saved: String should have at most 500 characters.",
    ),
    "too-many-days": (
        "start_trial",
        {"item_id": DUFFEL, "days": 366, "substitute_ids": []},
        "A trial runs 1 to 365 days.",
    ),
    "in-a-trial": (
        "start_trial",
        {"item_id": SUITCASE, "days": 7, "substitute_ids": []},
        "Navy hard-shell suitcase is in a trial already.",
    ),
    "self-substitute": (
        "start_trial",
        {"item_id": DUFFEL, "days": 7, "substitute_ids": [DUFFEL]},
        "The item cannot stand in for itself.",
    ),
    "substitute-in-a-trial": (
        "start_trial",
        {"item_id": DUFFEL, "days": 7, "substitute_ids": [SUITCASE]},
        "Navy hard-shell suitcase is in a trial, so it stands in for nothing.",
    ),
    "unknown-substitute": (
        "start_trial",
        {"item_id": DUFFEL, "days": 7, "substitute_ids": ["bogus"]},
        "substitute_ids must be an item ID, as the catalog lists them.",
    ),
}


@pytest.mark.parametrize("case", REFUSED_CALLS)
async def test_a_refused_tool_call_writes_nothing_and_tells_the_model_why(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
    case: str,
) -> None:
    name, arguments, error = REFUSED_CALLS[case]
    token = await create_account(api)
    _duffel, _backpack, suitcase = await fill_catalog(api, token)
    account_id = await account_id_of(db_connection, token)
    await start(db_connection, account_id, suitcase)
    await analyze(api, token, group(1, 2, 3))
    model = scripted(tool_calls((name, arguments)), turn("Nothing was written."))
    use_model(model)

    response = await start_session(api, token)

    assert response.status_code == 201, response.text
    [message] = response.json()["messages"]
    assert (message["turn"]["savedNotes"], message["turn"]["trials"]) == ([], [])
    assert json.loads(str(model.calls[1][-1].content)) == {"error": error}
    notes = await db_connection.scalars(select(Note.source))
    assert set(notes) == {"recognition"}
    trials = await db_connection.scalars(select(Trial.item_id))
    assert list(trials) == [uuid.UUID(suitcase)]


async def test_a_full_list_of_notes_refuses_the_note(
    api: httpx.AsyncClient, use_model: Callable[[BaseChatModel], None]
) -> None:
    token = await create_account(api)
    duffel, _backpack, _suitcase = await fill_catalog(api, token)
    notes = [note(f"Note {number}") for number in range(MAX_NOTES_PER_ITEM)]
    item = {**ITEM, "name": NAMES[0], "notes": notes}
    assert (await put_item(api, token, duffel, item)).status_code == 200
    await analyze(api, token, group(1, 2))
    model = scripted(
        tool_calls(("save_note", {"text": "One more.", "item_id": DUFFEL})),
        turn("The item has no room for a note."),
    )
    use_model(model)

    response = await start_session(api, token)

    assert response.status_code == 201, response.text
    assert json.loads(str(model.calls[1][-1].content)) == {
        "error": "The item has 30 notes already, the most it can have."
    }
    assert len((await get_item(api, token, duffel)).json()["notes"]) == MAX_NOTES_PER_ITEM


async def test_a_later_turn_replays_the_last_turns_and_reads_the_catalog_again(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    duffel, backpack, suitcase = await fill_catalog(api, token)
    account_id = await account_id_of(db_connection, token)
    await analyze(api, token, group(1, 2))
    use_model(scripted(turn(candidates=[candidate(DUFFEL, BACKPACK)], question="Two bags?")))
    response = await start_session(api, token)
    assert response.status_code == 201, response.text
    session_id = response.json()["id"]
    # Between the turns: a note on the duffel, and a trial of the suitcase
    item = {**ITEM, "name": NAMES[0], "notes": [note("Lives in the hall.", "user")]}
    assert (await put_item(api, token, duffel, item)).status_code == 200
    await start(db_connection, account_id, suitcase, days=5, substitutes="the duffel")
    model = scripted(turn("Then the backpack.", [candidate(BACKPACK, DUFFEL, SUITCASE)]))
    use_model(model)

    response = await send(api, token, session_id, "I take one bag.")

    assert response.status_code == 200, response.text
    # The suitcase is in a trial, so it is no substitute
    assert response.json()["candidates"] == [
        returned(candidate(BACKPACK, DUFFEL), [duffel, backpack, suitcase])
    ]
    [messages] = model.calls
    prompt = messages[0].text
    assert f"- ID {DUFFEL}: Gray weekender duffel (" in prompt
    assert "\n  - Lives in the hall.\n" in prompt
    assert (
        f"# Active trials\n\n- ID {SUITCASE}, Navy hard-shell suitcase, until "
        f"{(today() + timedelta(days=5)).isoformat()}; substitutes: the duffel\n" in prompt
    )
    assert [type(message) for message in messages[1:]] == [HumanMessage, AIMessage, HumanMessage]
    assert messages[1].text == OPENING
    replayed = json.loads(messages[2].text)
    assert replayed == {
        "reply": "The duffel is the first candidate.",
        "candidates": [candidate(DUFFEL, BACKPACK)],
        "question": "Two bags?",
        "saved_notes": [],
        "trials": [],
    }
    assert messages[3].text == "I take one bag."
    response = await api.get(f"{PATH}/{session_id}", headers=bearer(token))
    assert [message["text"] for message in response.json()["messages"]] == [
        OPENING,
        "I take one bag.",
    ]
    # Each exchange keeps what its turn billed.
    assert [message["usage"] for message in response.json()["messages"]] == [BILLED, BILLED]
    assert response.json()["updatedAt"] >= response.json()["createdAt"]


async def test_an_exchange_stored_without_its_usage_reads_with_none(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)
    await analyze(api, token, group(1, 2))
    use_model(scripted(turn()))
    response = await start_session(api, token)
    assert response.status_code == 201, response.text
    session_id = response.json()["id"]
    [message] = (await db_connection.execute(select(DeclutteringSession.messages))).scalar_one()
    del message["usage"]
    await db_connection.execute(update(DeclutteringSession).values(messages=[message]))

    response = await api.get(f"{PATH}/{session_id}", headers=bearer(token))

    assert response.status_code == 200
    assert response.json()["messages"][0]["usage"] is None


async def test_the_history_holds_the_last_ten_turns(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)
    await analyze(api, token, group(1, 2))
    use_model(scripted(turn("Turn 0")))
    response = await start_session(api, token)
    assert response.status_code == 201, response.text
    session_id = response.json()["id"]
    for number in range(1, MAX_REPLAYED_TURNS + 1):
        use_model(scripted(turn(f"Turn {number}")))
        response = await send(api, token, session_id, f"Message {number}")
        assert response.status_code == 200, response.text
    model = scripted(turn("The last."))
    use_model(model)

    response = await send(api, token, session_id, "The last message")

    assert response.status_code == 200
    [messages] = model.calls
    assert [message.text for message in messages[1::2]] == [
        f"Message {number}" for number in range(1, MAX_REPLAYED_TURNS + 1)
    ] + ["The last message"]
    assert json.loads(messages[2].text)["reply"] == "Turn 1"
    assert await session_rows(db_connection) == [("open", MAX_REPLAYED_TURNS + 2)]


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({}, "missing"),
        ({"text": ""}, "blank"),
        ({"text": " \n"}, "blank"),
        ({"text": "a\x00b"}, "nul_character"),
        ({"text": "x" * (MAX_MESSAGE_LENGTH + 1)}, "string_too_long"),
        ({"text": 5}, "string_type"),
        ({"text": "Hi", "role": "user"}, "extra_forbidden"),
    ],
    ids=["missing", "empty", "blank", "nul", "too-long", "number", "unknown-field"],
)
async def test_a_bad_message_is_rejected_before_any_model_call(
    api: httpx.AsyncClient,
    use_model: Callable[[BaseChatModel], None],
    body: dict[str, Any],
    code: str,
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)
    await analyze(api, token, group(1, 2))
    use_model(scripted(turn()))
    response = await start_session(api, token)
    assert response.status_code == 201, response.text
    session_id = response.json()["id"]
    model = scripted(turn("Never reached."))
    use_model(model)

    response = await api.post(f"{PATH}/{session_id}/messages", json=body, headers=bearer(token))

    assert [problem_code for _, problem_code in problems(response)] == [code]
    assert model.calls == []


async def test_a_closed_session_takes_no_message_and_stays_readable(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)
    await analyze(api, token, group(1, 2))
    use_model(scripted(turn()))
    response = await start_session(api, token)
    assert response.status_code == 201, response.text
    session_id = response.json()["id"]
    model = scripted(turn("Never reached."))
    use_model(model)

    response = await api.post(f"{PATH}/{session_id}/close", headers=bearer(token))

    assert response.status_code == 204
    assert response.content == b""
    response = await send(api, token, session_id, "One more thing")
    assert problems(response) == [("path.session_id", "session_closed")]
    assert model.calls == []
    response = await api.get(f"{PATH}/{session_id}", headers=bearer(token))
    assert response.status_code == 200
    assert (response.json()["status"], len(response.json()["messages"])) == ("closed", 1)
    closed_at = response.json()["updatedAt"]
    # Closing it again changes nothing
    assert (await api.post(f"{PATH}/{session_id}/close", headers=bearer(token))).status_code == 204
    response = await api.get(f"{PATH}/{session_id}", headers=bearer(token))
    assert response.json()["updatedAt"] == closed_at


async def test_the_list_holds_the_account_s_sessions_the_open_ones_first(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token, other_token = await create_account(api), await create_account(api)
    await fill_catalog(api, token)
    await analyze(api, token, group(1, 2), group(2, 3, title="Luggage"))
    ids = []
    for index in (0, 1, 0):
        use_model(scripted(turn()))
        response = await start_session(api, token, index)
        assert response.status_code == 201, response.text
        ids.append(response.json()["id"])
    first, second, third = ids
    assert (await api.post(f"{PATH}/{second}/close", headers=bearer(token))).status_code == 204
    use_model(scripted(turn("Again.")))
    assert (await send(api, token, first, "Again")).status_code == 200

    response = await api.get(PATH, headers=bearer(token))

    assert response.status_code == 200
    sessions = response.json()["sessions"]
    assert [(session["id"], session["status"]) for session in sessions] == [
        (first, "open"),
        (third, "open"),
        (second, "closed"),
    ]
    assert [session["group"]["title"] for session in sessions] == [
        "Two bags for the same trips",
        "Two bags for the same trips",
        "Luggage",
    ]
    # Another account sees none of them
    response = await api.get(PATH, headers=bearer(other_token))
    assert response.json() == {"sessions": []}
    for method, path in [
        ("GET", f"{PATH}/{first}"),
        ("POST", f"{PATH}/{first}/messages"),
        ("POST", f"{PATH}/{first}/close"),
    ]:
        response = await api.request(
            method,
            path,
            json={"text": "Hi"} if "messages" in path else None,
            headers=bearer(other_token),
        )
        assert response.status_code == 404, path
        assert response.json()["error"]["message"] == "No session has this ID."
    assert (await api.get(f"{PATH}/{uuid.uuid4()}", headers=bearer(token))).status_code == 404


def endless_tool_calls() -> ScriptedChatModel:
    # A new message each time: the agent runs a tool call with a given ID only once.
    return ScriptedChatModel(
        messages=(
            tool_calls(("save_note", {"text": f"Fact {number}.", "item_id": None}))
            for number in itertools.count()
        )
    )


# A model that fails the turn, with the status and code of the failure, and how many model
# calls the turn billed before it
FAILED_TURNS: dict[str, tuple[Callable[[], BaseChatModel], int, str, int]] = {
    "model-limit": (endless_tool_calls, 502, "call_limit_exceeded", MODEL_CALL_LIMIT),
    "free-text": (
        lambda: scripted(AIMessage(content="Just text.")),
        502,
        "invalid_model_output",
        0,
    ),
    "connection": (
        lambda: scripted(httpx.ConnectError("refused")),
        502,
        "provider_error",
        0,
    ),
    "timeout": (lambda: scripted(httpx.ReadTimeout("slow")), 504, "provider_timeout", 0),
}


@pytest.mark.parametrize("case", FAILED_TURNS)
async def test_a_failed_opening_turn_leaves_no_session_and_records_what_it_billed(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
    case: str,
) -> None:
    build_model, status, code, billed_count = FAILED_TURNS[case]
    token = await create_account(api)
    await fill_catalog(api, token)
    await analyze(api, token, group(1, 2))
    use_model(build_model())

    response = await start_session(api, token)

    assert response.status_code == status
    body = response.json()
    assert body["error"]["code"] == code
    if billed_count:
        assert body["usage"] == {
            "model": CHAT_MODEL,
            "promptTokens": 100 * billed_count,
            "completionTokens": 20 * billed_count,
            "totalTokens": 120 * billed_count,
            "costCents": round(0.01 * billed_count, 6),
        }
    else:
        assert body["usage"] is None
    assert (
        await billed_calls(db_connection)
        == [("decluttering", CHAT_MODEL, 120, code)] * billed_count
    )
    assert await session_rows(db_connection) == []
    assert (await api.get(PATH, headers=bearer(token))).json() == {"sessions": []}


async def test_a_failed_later_turn_leaves_the_session_as_it_was_and_the_notes_it_saved(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)
    await analyze(api, token, group(1, 2))
    use_model(scripted(turn()))
    response = await start_session(api, token)
    assert response.status_code == 201, response.text
    session_id = response.json()["id"]
    use_model(
        scripted(
            tool_calls(("save_note", {"text": "I never take two bags.", "item_id": None})),
            httpx.ReadTimeout("slow"),
        )
    )

    response = await send(api, token, session_id, "Never two bags.")

    assert response.status_code == 504
    assert response.json()["error"]["code"] == "provider_timeout"
    assert await session_rows(db_connection) == [("open", 1)]
    assert stored_notes(await api.get("/api/profile", headers=bearer(token))) == [
        note("I never take two bags.", "decluttering")
    ]
    assert await billed_calls(db_connection) == [
        ("decluttering", CHAT_MODEL, 120, None),
        ("decluttering", CHAT_MODEL, 120, "provider_timeout"),
    ]


def test_without_a_key_the_sessions_are_not_configured_and_call_nobody(
    make_settings: Callable[..., Settings],
) -> None:
    # The route fails before its first query, so this app needs no database.
    app = without_accounts(create_app(make_settings(openrouter_api_key=None)))

    with TestClient(app) as client, respx.mock:
        response = client.post(PATH, json={"groupIndex": 0}, headers=CLIENT_HEADERS)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "not_configured"


async def test_the_log_line_has_counts_but_no_text(
    api: httpx.AsyncClient,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)
    await analyze(api, token, group(1, 2))
    use_model(scripted(turn()))
    response = await start_session(api, token)
    assert response.status_code == 201, response.text
    session_id = response.json()["id"]
    use_model(
        scripted(
            tool_calls(("save_note", {"text": "I never take two bags.", "item_id": None})),
            turn(
                "Saved.",
                [candidate(DUFFEL, BACKPACK, "not-an-id")],
                question="Which trips?",
            ),
        )
    )

    with caplog.at_level(logging.INFO):
        response = await send(api, token, session_id, "Never two bags, honestly.")

    assert response.status_code == 200, response.text
    fields = log_fields(caplog, f"{PATH}/{session_id}/messages")
    assert {
        key: value for key, value in fields.items() if key not in ("request_id", "latency_ms")
    } == {
        "method": "POST",
        "path": f"{PATH}/{session_id}/messages",
        "status": 200,
        "model": CHAT_MODEL,
        "turn_count": 1,
        "model_call_count": 2,
        "tool_call_count": 1,
        "reply_length": len("Saved."),
        "asked_question": True,
        "candidate_count": 1,
        "dropped_ids": ["not-an-id"],
        "saved_note_count": 1,
        "started_trial_count": 0,
    }
    for text in ("Never two bags", "Saved.", "Which trips", "Gray weekender duffel"):
        assert text not in caplog.text


async def test_the_turn_is_traced_under_the_request_id(
    app: FastAPI, api: httpx.AsyncClient, use_model: Callable[[BaseChatModel], None]
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)
    await analyze(api, token, group(1, 2))
    client = RecordingClient()
    assert app.state.tracing is None
    app.state.tracing = Tracing(client, "loot-explorer")
    use_model(scripted(turn()))

    response = await start_session(api, token)

    assert response.status_code == 201, response.text
    (root,) = client.roots()
    assert root["id"] == uuid.UUID(response.headers["X-Request-ID"])
    assert (root["name"], root["session_name"]) == ("decluttering", "loot-explorer")
    assert root["inputs"]["messages"][0].content == OPENING


async def test_a_deleted_session_leaves_its_trial_without_a_session(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    duffel, _backpack, _suitcase = await fill_catalog(api, token)
    account_id = await account_id_of(db_connection, token)
    stored_group = DeclutteringGroup(
        title="Bags", purposes=[Purpose(text="trips", inferred=False)], why="Why.", item_ids=[]
    )
    now = datetime.now(UTC)
    async with joined_session(db_connection) as session:
        stored = await create_session(session, account_id, stored_group, now)
        trial = await start_trial(session, account_id, uuid.UUID(duffel), 7, "", now, stored.id)
        await session.commit()
        session_id, trial_id = stored.id, trial.id
    assert (
        await db_connection.scalar(select(Trial.session_id).where(Trial.id == trial_id))
        == session_id
    )

    await db_connection.execute(
        delete(DeclutteringSession).where(DeclutteringSession.id == session_id)
    )

    assert await db_connection.scalar(select(Trial.session_id).where(Trial.id == trial_id)) is None
    response = await api.get("/api/decluttering/trials", headers=bearer(token))
    assert [listed["id"] for listed in response.json()["trials"]] == [str(trial_id)]


def test_grounding_keeps_the_group_and_the_catalog_only() -> None:
    suitcase, duffel, backpack, parka = (uuid.uuid4() for _ in range(4))
    numbers = {1: suitcase, 2: duffel, 3: backpack, 4: parka}
    # The duffel's digits with the backpack's letter
    miscopied = handle(2)[:-1] + handle(3)[-1]
    model_turn = Turn(
        reply="Ranked.",
        candidates=[
            Candidate(
                item_id=handle(2),
                why="w",
                substitute_ids=[handle(2), handle(4), "x" * 40, handle(3), handle(3), miscopied],
                losses="l",
                benefit="b",
            ),
            Candidate(item_id=handle(4), why="w", losses="l", benefit="b"),
            Candidate(item_id="bogus", why="w", losses="l", benefit="b"),
            Candidate(item_id=str(duffel), why="w", losses="l", benefit="b"),
        ],
        question="Q?",
    )

    grounded = ground(model_turn, [suitcase, duffel], numbers, [backpack])

    assert (grounded.reply, grounded.question) == ("Ranked.", "Q?")
    [candidate] = grounded.candidates
    assert (candidate.item_id, candidate.substitute_ids) == (duffel, [parka])
    # The duplicate is dropped twice, as the model gave it, and a UUID is no handle
    assert grounded.dropped_ids == [
        handle(2),
        "x" * 36,
        handle(3),
        handle(3),
        miscopied,
        handle(4),
        "bogus",
        str(duffel),
    ]
