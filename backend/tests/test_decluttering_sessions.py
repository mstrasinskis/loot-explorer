"""The decluttering sessions on the test database, with a scripted model and a mocked assessment:
the start, streamed as events, which finds the target among the catalog or the chosen items and
runs the opening turn, with the usage records, the starts that open nothing, the bodies and the
sessions the routes reject, the list and the session, the turns' tools that write notes and
start trials, the tool results the model sees, the replay of the turns, an exchange stored
without its usage, the outcomes, which settle the items, the failed turns, the log lines, the
trace, a client that leaves, and the account scope."""

import itertools
import json
import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import anyio
import httpx
import pytest
import respx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from app.assistant.schemas import MAX_MESSAGE_LENGTH
from app.catalog.fields import MAX_NOTES_PER_ITEM
from app.catalog.handles import handle
from app.config import Settings
from app.crypto import place, seal_json, unseal_json
from app.decluttering.agent import MODEL_CALL_LIMIT, OPENING, get_decluttering_model
from app.decluttering.assessment import OUTPUT_SCHEMA_NAME
from app.decluttering.prompts import SESSION_RULES
from app.decluttering.schemas import Assessment, Target
from app.decluttering.sessions import (
    MAX_REPLAYED_TURNS,
    SKIP_DAYS,
    close_session,
    create_session,
    open_messages,
    settled_items,
)
from app.decluttering.trials import end_trial, open_substitutes, start_trial
from app.llm.tracing import Tracing
from app.main import create_app
from app.models import DeclutteringSession, Note, Trial, UsageRecord
from tests.assistant import PacedChatModel, ScriptedChatModel, scripted, tool_calls
from tests.conftest import bearer, create_account, joined_session, without_accounts
from tests.helpers import (
    CHAT_MODEL,
    CLIENT_HEADERS,
    OPENROUTER_URL,
    USAGE,
    completion,
    direction,
    embeddings_body,
    stream_over_asgi,
    vector,
)
from tests.items import ITEM, function, get_item, new_id, note, put_item
from tests.test_decluttering_trials import start as start_a_trial
from tests.test_decluttering_trials import today
from tests.tracing import RecordingClient
from tests.vectors import KEPT_SIMILARITY, keyed_account

pytestmark = pytest.mark.anyio

PATH = "/api/decluttering/sessions"
# What one scripted model call bills, and what the mocked assessment bills
TURN_BILLED = {
    "model": CHAT_MODEL,
    "promptTokens": 100,
    "completionTokens": 20,
    "totalTokens": 120,
    "costCents": 0.01,
}
ASSESSMENT_BILLED = {
    "model": CHAT_MODEL,
    "promptTokens": 1850,
    "completionTokens": 420,
    "totalTokens": 2270,
    "costCents": 0.0321,
}
# What a start bills: the assessment and the opening turn
START_BILLED = {
    "model": CHAT_MODEL,
    "promptTokens": 1950,
    "completionTokens": 440,
    "totalTokens": 2390,
    "costCents": 0.0421,
}

# The three bags, which fill_catalog() numbers in the order of NAMES, each with one function:
# the duffel's and the backpack's lie 0.9 from each other, the suitcase's apart from both, so the
# duffel and the backpack could replace each other, and nothing the suitcase.
NAMES = ["Gray weekender duffel", "Olive roll-top backpack", "Navy hard-shell suitcase"]
FUNCTIONS = {
    NAMES[0]: "packs for a weekend",
    NAMES[1]: "carries clothes for a weekend",
    NAMES[2]: "rolls through airports",
}
VECTORS: dict[str, list[float]] = {
    "packs for a weekend": direction(1, 0),
    "carries clothes for a weekend": direction(0.9, 0.43589),
    "rolls through airports": direction(0, 1),
    "boils water": direction(0, 0, 1),
    "heats water on a hob": direction(0, 0, 0.9, 0.43589),
}
# The bags' handles: the model names them, and the API returns their IDs
HANDLES = [handle(number) for number in (1, 2, 3)]
DUFFEL, BACKPACK, SUITCASE = HANDLES


@pytest.fixture
def use_model(app: FastAPI) -> Callable[[BaseChatModel], None]:
    """Give the app a model of the test's for the sessions."""

    def use(model: BaseChatModel) -> None:
        app.dependency_overrides[get_decluttering_model] = lambda: model

    return use


def embed_by_text(request: httpx.Request) -> httpx.Response:
    """Answer an embeddings request with the vector of each function, and a default for an
    item's text, without usage, so that the saves record none."""
    texts = json.loads(request.content)["input"]
    vectors = (VECTORS.get(text, vector(1)) for text in texts)
    return httpx.Response(200, json=embeddings_body(*vectors, usage=None))


@pytest.fixture(autouse=True)
def embed(embeddings_route: respx.Route) -> None:
    """The functions get their vectors, so that the search finds the replacements."""
    embeddings_route.mock(side_effect=embed_by_text)


def assessed(item_handle: str, **overrides: Any) -> dict[str, Any]:
    """The model's assessment of an item, as the schema shapes it: by default a tentative one
    of the duffel, which the backpack covers."""
    covered = [{"function": "packs for a weekend", "replacement_ids": [BACKPACK]}]
    return {
        "item_id": item_handle,
        "covered": covered if item_handle == DUFFEL else [],
        "uncovered": [],
        "doubt": None,
        "verdict": "tentative",
        "why": "The backpack packs the same weekends.",
        **overrides,
    }


def answer_with(
    outbound: respx.MockRouter, *assessments: dict[str, Any], usage: object = USAGE
) -> respx.Route:
    """The assessment's answer, for every call of the test."""
    body = completion({"assessments": list(assessments)}, usage=usage)
    return outbound.post(OPENROUTER_URL).mock(return_value=httpx.Response(200, json=body))


def turn(
    reply: str = "The backpack covers the duffel's weekends.", question: str | None = None
) -> AIMessage:
    """A model call that gives the turn."""
    return tool_calls(("Turn", {"reply": reply, "question": question}))


def target(item_id: uuid.UUID) -> Target:
    """A target without replacements, for a session created through the service."""
    assessment = Assessment(
        verdict="none", why="Nothing covers it.", covered=[], uncovered=[], doubt=None
    )
    return Target(item_id=item_id, replacements=[], assessment=assessment)


async def add_item(api: httpx.AsyncClient, token: str, name: str, **fields: Any) -> str:
    item_id = new_id()
    item = {**ITEM, "name": name, **fields}
    assert (await put_item(api, token, item_id, item)).status_code == 201
    return item_id


async def fill_catalog(api: httpx.AsyncClient, token: str) -> list[str]:
    """The three bags, in the order of their IDs and of NAMES, each with its function."""
    ids = sorted(new_id() for _ in NAMES)
    for item_id, name in zip(ids, NAMES, strict=True):
        item = {
            **ITEM,
            "name": name,
            "notes": [note(f"Packs for a weekend: {name}.")],
            "functions": [function(FUNCTIONS[name])],
        }
        assert (await put_item(api, token, item_id, item)).status_code == 201
    return ids


async def start_session(
    api: httpx.AsyncClient, token: str, body: dict[str, Any] | None = None
) -> httpx.Response:
    return await api.post(PATH, json=body, headers=bearer(token))


def events_of(response: httpx.Response) -> list[dict[str, Any]]:
    """The data of each event of a start's stream, in order."""
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    return [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]


def session_of(response: httpx.Response) -> dict[str, Any]:
    """The session of a start that opened one, after its three steps."""
    events = events_of(response)
    assert [event["type"] for event in events] == ["step", "step", "step", "session"], events
    assert [event["step"] for event in events[:3]] == ["replacements", "assessment", "opening"]
    return events[3]["session"]


async def open_session(
    api: httpx.AsyncClient,
    token: str,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
    question: str | None = None,
) -> str:
    """A session on the duffel, opened with a scripted turn, and its ID."""
    answer_with(outbound, assessed(DUFFEL))
    use_model(scripted(turn(question=question)))
    return session_of(await start_session(api, token))["id"]


async def send(api: httpx.AsyncClient, token: str, session_id: str, text: str) -> httpx.Response:
    return await api.post(
        f"{PATH}/{session_id}/messages", json={"text": text}, headers=bearer(token)
    )


async def close(
    api: httpx.AsyncClient, token: str, session_id: str, outcome: str | None
) -> httpx.Response:
    return await api.post(
        f"{PATH}/{session_id}/close",
        json=None if outcome is None else {"outcome": outcome},
        headers=bearer(token),
    )


async def billed_calls(db_connection: AsyncConnection) -> list[tuple[Any, ...]]:
    result = await db_connection.execute(
        select(
            UsageRecord.kind, UsageRecord.model, UsageRecord.total_tokens, UsageRecord.error_code
        ).order_by(UsageRecord.id)
    )
    return [tuple(row) for row in result]


async def session_rows(db_connection: AsyncConnection, token: str) -> list[tuple[str, int]]:
    """Each session's status and its number of turns, all in the account of `token`."""
    account = await keyed_account(db_connection, token)
    async with joined_session(db_connection) as session:
        rows = await session.scalars(
            select(DeclutteringSession).order_by(DeclutteringSession.created_at)
        )
        return [(row.status, len(open_messages(account.key, row))) for row in rows]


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


# The start


async def test_a_start_finds_the_target_runs_the_opening_turn_and_keeps_the_session(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    duffel, backpack, _suitcase = await fill_catalog(api, token)
    assessment = assessed(DUFFEL, doubt="Do you ever take two bags?")
    route = answer_with(outbound, assessment)
    model = scripted(turn(question="Do you ever take two bags?"))
    use_model(model)

    response = await start_session(api, token)

    body = session_of(response)
    session_id = body.pop("id")
    created_at, updated_at = body.pop("createdAt"), body.pop("updatedAt")
    [replacement] = body["target"]["replacements"]
    [match] = replacement["matches"]
    assert match.pop("similarity") == pytest.approx(0.9, abs=KEPT_SIMILARITY)
    assert body == {
        "status": "open",
        "target": {
            "itemId": duffel,
            "replacements": [
                {
                    "itemId": backpack,
                    "matches": [
                        {
                            "function": "packs for a weekend",
                            "replacementFunction": "carries clothes for a weekend",
                        }
                    ],
                }
            ],
            "assessment": {
                "verdict": "tentative",
                "why": "The backpack packs the same weekends.",
                "covered": [{"function": "packs for a weekend", "replacementIds": [backpack]}],
                "uncovered": [],
                "doubt": "Do you ever take two bags?",
            },
        },
        "outcome": None,
        "messages": [
            {
                "text": OPENING,
                "turn": {
                    "reply": "The backpack covers the duffel's weekends.",
                    "question": "Do you ever take two bags?",
                    "savedNotes": [],
                    "trials": [],
                },
                "usage": TURN_BILLED,
            }
        ],
        "usage": START_BILLED,
    }
    assert created_at <= updated_at
    # The assessment got the shortlist, the duffel with the backpack, and nothing of the suitcase
    sent = json.loads(route.calls[0].request.content)
    assert sent["model"] == CHAT_MODEL
    assert sent["response_format"]["json_schema"]["name"] == OUTPUT_SCHEMA_NAME
    assert sent["messages"][1]["content"] == (
        f"Today is {today().isoformat()}.\n\n# Items\n\n"
        f"## ID {DUFFEL}: Gray weekender duffel (bags; beige; used weekly)\n"
        "Functions: packs for a weekend\n"
        "- Packs for a weekend: Gray weekender duffel.\n\n"
        "Could be replaced by:\n"
        f"- ID {BACKPACK}: Olive roll-top backpack (bags; beige; used weekly)\n"
        "  Functions: carries clothes for a weekend\n"
        "  Near: packs for a weekend ≈ carries clothes for a weekend\n"
        "  - Packs for a weekend: Olive roll-top backpack.\n\n"
        "# About the person\n\nNothing is known about the person.\n"
    )
    # The prompt holds the target with its replacement, the assessment, the rest and the date
    [messages] = model.calls
    assert isinstance(messages[0], SystemMessage)
    prompt = messages[0].text
    assert prompt.startswith(SESSION_RULES)
    assert (
        f"# The target\n\n- ID {DUFFEL}: Gray weekender duffel (bags; beige; used weekly; "
        "bought for $12, upkeep $0 a year)\n  Functions: packs for a weekend\n"
        "  - Packs for a weekend: Gray weekender duffel.\n\n"
        f"# The replacements\n\n- ID {BACKPACK}: Olive roll-top backpack (bags; beige; used weekly)\n"
        "  Functions: carries clothes for a weekend\n"
        "  Near: packs for a weekend ≈ carries clothes for a weekend\n"
        "  - Packs for a weekend: Olive roll-top backpack.\n\n"
        "# The assessment\n\nThe assessment is tentative: the replacements cover most of it, or a "
        "doubt remains.\n\nThe backpack packs the same weekends.\n\n"
        f"- Covered: packs for a weekend (ID {BACKPACK})\n- Uncovered: nothing\n"
        "- Doubt: Do you ever take two bags?\n\n"
        f"# The rest of the catalog\n\n- ID {SUITCASE}: Navy hard-shell suitcase (bags; beige; "
        "used weekly)\n\n# About the person\n\nNothing is known about the person.\n\n"
        f"# Active trials\n\nNone.\n\nToday is {today().isoformat()}.\n"
    ) in prompt
    assert [(type(message), message.text) for message in messages[1:]] == [(HumanMessage, OPENING)]
    assert model.tool_names == ["save_note", "start_trial", "Turn"]
    assert await billed_calls(db_connection) == [
        ("decluttering", CHAT_MODEL, 2270, None),
        ("decluttering", CHAT_MODEL, 120, None),
    ]
    # The list and the session show it
    response = await api.get(PATH, headers=bearer(token))
    assert response.status_code == 200
    [listed] = response.json()["sessions"]
    assert listed["id"] == session_id
    assert set(listed) == {"id", "status", "createdAt", "updatedAt", "target", "outcome"}
    assert listed["target"]["itemId"] == duffel
    response = await api.get(f"{PATH}/{session_id}", headers=bearer(token))
    assert response.status_code == 200
    assert response.json()["messages"][0]["turn"]["question"] == "Do you ever take two bags?"
    assert "usage" not in response.json()


async def test_the_target_is_the_first_confident_item_of_the_shortlist(
    api: httpx.AsyncClient,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    duffel, _backpack, _suitcase = await fill_catalog(api, token)
    # Two kettles, the electric one never used, so that it ranks before the duffel
    await add_item(
        api, token, "Electric kettle", functions=[function("boils water")], daysBetweenUses=0
    )
    await add_item(api, token, "Stovetop kettle", functions=[function("heats water on a hob")])
    kettle_handle = handle(4)
    assessments = [
        assessed(kettle_handle, why="The stovetop kettle boils water too, more slowly."),
        assessed(DUFFEL, verdict="confident"),
    ]
    route = answer_with(outbound, *assessments)
    use_model(scripted(turn("The backpack covers every weekend.")))

    with caplog.at_level(logging.INFO):
        response = await start_session(api, token)

    body = session_of(response)
    assert body["target"]["itemId"] == duffel
    assert body["target"]["assessment"]["verdict"] == "confident"
    # The shortlist went to the assessment in its order, the kettle first
    content = json.loads(route.calls[0].request.content)["messages"][1]["content"]
    assert content.index(f"## ID {kettle_handle}: Electric kettle") < content.index(
        f"## ID {DUFFEL}: Gray weekender duffel"
    )
    # The stovetop kettle, which the electric one could replace, waits: it is a replacement here
    assert f"## ID {handle(5)}: Stovetop kettle" not in content
    assert f"\n- ID {handle(5)}: Stovetop kettle (" in content
    assert f"## ID {SUITCASE}" not in content
    fields = log_fields(caplog, PATH)
    assert {
        key: value for key, value in fields.items() if key not in ("request_id", "latency_ms")
    } == {
        "method": "POST",
        "path": PATH,
        "status": 200,
        "model": CHAT_MODEL,
        "chosen_count": 0,
        "item_count": 5,
        "candidate_count": 2,
        "upstream_status": 200,
        "prompt_tokens": 1850,
        "completion_tokens": 420,
        "total_tokens": 2270,
        "cost_cents": 0.0321,
        "output_chars": len(json.dumps({"assessments": assessments})),
        "assessed": 2,
        "dropped_assessments": 0,
        "verdict": "confident",
        "turn_count": 0,
        "model_call_count": 1,
        "tool_call_count": 0,
        "reply_length": len("The backpack covers every weekend."),
        "asked_question": False,
        "saved_note_count": 0,
        "started_trial_count": 0,
    }
    for text in ("Gray weekender duffel", "The backpack", "boils water", "stovetop kettle"):
        assert text not in caplog.text


async def test_a_chosen_item_is_the_target_whatever_its_replacements_and_its_open_session_comes_back(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    _duffel, _backpack, suitcase = await fill_catalog(api, token)
    route = answer_with(
        outbound, assessed(SUITCASE, verdict="none", why="Nothing else rolls through airports.")
    )
    model = scripted(turn("Every item has a role: nothing else carries your work trips."))
    use_model(model)

    response = await start_session(api, token, {"itemIds": [suitcase]})

    body = session_of(response)
    assert body["target"] == {
        "itemId": suitcase,
        "replacements": [],
        "assessment": {
            "verdict": "none",
            "why": "Nothing else rolls through airports.",
            "covered": [],
            "uncovered": [],
            "doubt": None,
        },
    }
    content = json.loads(route.calls[0].request.content)["messages"][1]["content"]
    assert (
        f"## ID {SUITCASE}: Navy hard-shell suitcase (bags; beige; used weekly)\n"
        "Functions: rolls through airports\n"
        "- Packs for a weekend: Navy hard-shell suitcase.\n\n"
        "No other item has a function near its own.\n\n# About the person\n"
    ) in content
    [messages] = model.calls
    assert (
        "# The replacements\n\nNone found: no other item has a function near the target's.\n\n"
        in messages[0].text
    )
    # Started again on the item, the open session comes back, without a call
    response = await start_session(api, token, {"itemIds": [suitcase]})
    events = events_of(response)
    assert [event["type"] for event in events] == ["step", "session"]
    assert events[1]["session"]["id"] == body["id"]
    assert events[1]["session"]["usage"] is None
    assert (len(route.calls), len(model.calls)) == (1, 1)
    assert await session_rows(db_connection, token) == [("open", 1)]
    # The row holds the target and the turn only sealed.
    row = (
        await db_connection.execute(
            select(DeclutteringSession.target, DeclutteringSession.messages)
        )
    ).one()
    assert b"airports" not in row.target
    assert b"work trips" not in row.messages


async def test_a_start_among_chosen_items_picks_the_target_among_them(
    api: httpx.AsyncClient,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    duffel, backpack, suitcase = await fill_catalog(api, token)
    route = answer_with(
        outbound,
        assessed(
            BACKPACK,
            covered=[{"function": "carries clothes for a weekend", "replacement_ids": [DUFFEL]}],
            why="The duffel packs the same weekends.",
        ),
    )
    use_model(scripted(turn("The duffel covers the backpack's weekends.")))

    response = await start_session(api, token, {"itemIds": [backpack, suitcase]})

    body = session_of(response)
    assert body["target"]["itemId"] == backpack
    assert [replacement["itemId"] for replacement in body["target"]["replacements"]] == [duffel]
    # The duffel is not among the chosen, so it is no candidate, and it replaces the backpack still
    content = json.loads(route.calls[0].request.content)["messages"][1]["content"]
    assert content.count("\n## ID ") == 1
    assert f"\n- ID {DUFFEL}: Gray weekender duffel (" in content


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"itemIds": []}, "too_short"),
        ({"itemIds": "the duffel"}, "list_type"),
        ({"itemIds": ["the duffel"]}, "uuid_parsing"),
        ({"itemIds": ["repeated"]}, "repeated_item"),
        ({"itemIds": ["own"], "model": "gpt"}, "extra_forbidden"),
    ],
    ids=["empty", "not-a-list", "not-an-id", "repeated", "unknown-field"],
)
async def test_a_bad_body_is_rejected_before_the_run(
    api: httpx.AsyncClient,
    use_model: Callable[[BaseChatModel], None],
    body: dict[str, Any],
    code: str,
) -> None:
    token = await create_account(api)
    duffel, _backpack, _suitcase = await fill_catalog(api, token)
    model = scripted(turn("Never reached."))
    use_model(model)
    if body["itemIds"] == ["repeated"]:
        body = {"itemIds": [duffel, duffel]}
    elif body["itemIds"] == ["own"]:
        body = {**body, "itemIds": [duffel]}

    response = await api.post(PATH, json=body, headers=bearer(token))

    assert [problem_code for _, problem_code in problems(response)] == [code]
    assert model.calls == []


async def test_a_chosen_item_that_is_not_the_account_s_fails_the_run(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token, other_token = await create_account(api), await create_account(api)
    duffel, _backpack, _suitcase = await fill_catalog(api, token)
    other = await add_item(api, other_token, "Someone else's bag")
    model = scripted(turn("Never reached."))
    use_model(model)

    response = await start_session(api, token, {"itemIds": [duffel, other, new_id()]})

    events = events_of(response)
    assert events == [
        {"type": "step", "step": "replacements"},
        {
            "type": "error",
            "error": {
                "code": "invalid_request",
                "message": "body.itemIds: 2 of the items are not in the catalog",
                "details": [
                    {
                        "field": "body.itemIds",
                        "code": "unknown_item",
                        "message": "2 of the items are not in the catalog",
                    }
                ],
                "categories": None,
            },
            "usage": None,
        },
    ]
    assert model.calls == []
    assert await session_rows(db_connection, token) == []


async def test_a_catalog_without_a_replacement_opens_nothing_and_calls_nobody(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    # One bag with a function, and one without any: nothing replaces either
    await add_item(api, token, NAMES[2], functions=[function(FUNCTIONS[NAMES[2]])])
    await add_item(api, token, "Canvas tote bag")
    model = scripted(turn("Never reached."))
    use_model(model)

    with caplog.at_level(logging.INFO):
        response = await start_session(api, token)

    assert events_of(response) == [
        {"type": "step", "step": "replacements"},
        {"type": "nothing", "reason": "no_replacements", "usage": None},
    ]
    assert model.calls == []
    assert await billed_calls(db_connection) == []
    assert await session_rows(db_connection, token) == []
    fields = log_fields(caplog, PATH)
    assert (fields["item_count"], fields["candidate_count"]) == (2, 0)
    assert "verdict" not in fields


async def test_an_assessment_that_recommends_nothing_opens_nothing(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)
    answer_with(
        outbound, assessed(DUFFEL, verdict="none", uncovered=["packs for a weekend"], covered=[])
    )
    model = scripted(turn("Never reached."))
    use_model(model)

    response = await start_session(api, token)

    assert events_of(response) == [
        {"type": "step", "step": "replacements"},
        {"type": "step", "step": "assessment"},
        {"type": "nothing", "reason": "no_recommendation", "usage": ASSESSMENT_BILLED},
    ]
    assert model.calls == []
    assert await billed_calls(db_connection) == [("decluttering", CHAT_MODEL, 2270, None)]
    assert await session_rows(db_connection, token) == []


@pytest.mark.parametrize(
    ("answer", "chosen", "message"),
    [
        (completion("not json"), False, "The model output is not valid JSON."),
        (
            completion({"assessments": [assessed(BACKPACK)]}),
            True,
            "The model did not assess the item.",
        ),
    ],
    ids=["not-json", "unassessed"],
)
async def test_a_failed_assessment_ends_the_start_with_its_code_and_records_the_usage(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
    answer: dict[str, Any],
    chosen: bool,
    message: str,
) -> None:
    token = await create_account(api)
    duffel, _backpack, _suitcase = await fill_catalog(api, token)
    outbound.post(OPENROUTER_URL).mock(return_value=httpx.Response(200, json=answer))
    model = scripted(turn("Never reached."))
    use_model(model)

    response = await start_session(api, token, {"itemIds": [duffel]} if chosen else None)

    assert events_of(response)[2:] == [
        {
            "type": "error",
            "error": {
                "code": "invalid_model_output",
                "message": message,
                "details": None,
                "categories": None,
            },
            "usage": ASSESSMENT_BILLED,
        }
    ]
    assert model.calls == []
    assert await billed_calls(db_connection) == [
        ("decluttering", CHAT_MODEL, 2270, "invalid_model_output")
    ]
    assert await session_rows(db_connection, token) == []


# The outcomes


async def test_an_item_discussed_or_kept_is_no_target_again_until_it_is_edited(
    api: httpx.AsyncClient,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    duffel, backpack, _suitcase = await fill_catalog(api, token)
    # One answer serves every start: the mapping keeps the assessment of the shortlisted item.
    answer_with(
        outbound,
        assessed(DUFFEL),
        assessed(
            BACKPACK,
            covered=[{"function": "carries clothes for a weekend", "replacement_ids": [DUFFEL]}],
        ),
    )
    use_model(scripted(*(turn() for _ in range(4))))

    first = session_of(await start_session(api, token))
    assert first["target"]["itemId"] == duffel
    # The duffel is under discussion, so the next start looks at the backpack, which the duffel
    # replaces still
    second = session_of(await start_session(api, token))
    assert second["target"]["itemId"] == backpack
    assert [r["itemId"] for r in second["target"]["replacements"]] == [duffel]
    # Both under discussion: nothing stands out
    assert events_of(await start_session(api, token))[-1] == {
        "type": "nothing",
        "reason": "no_replacements",
        "usage": None,
    }
    # Keeping the duffel settles it, and closing without a decision frees the backpack
    assert (await close(api, token, first["id"], "keep")).status_code == 204
    assert (await close(api, token, second["id"], None)).status_code == 204
    third = session_of(await start_session(api, token))
    assert third["target"]["itemId"] == backpack
    assert (await close(api, token, third["id"], "skip")).status_code == 204
    # Editing the duffel makes it a target again
    item = {**ITEM, "name": NAMES[0], "functions": [function(FUNCTIONS[NAMES[0]])]}
    assert (await put_item(api, token, duffel, item)).status_code == 200
    fourth = session_of(await start_session(api, token))
    assert fourth["target"]["itemId"] == duffel


async def test_the_settled_items_are_those_discussed_kept_skipped_lately_or_tried(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    account = await keyed_account(db_connection, token)
    account_id = account.id
    names = [
        "discussed",
        "kept",
        "kept, then edited",
        "skipped",
        "skipped long ago",
        "tried",
        "tried, then edited",
        "closed without a decision",
    ]
    ids = {name: uuid.UUID(await add_item(api, token, name)) for name in names}
    now = datetime.now(UTC)
    # Before the items were created, so that an edit came after the decision
    before = now - timedelta(days=1)
    async with joined_session(db_connection) as session:
        await create_session(session, account.key, account_id, target(ids["discussed"]), now)
        for name, outcome, at in [
            ("kept", "keep", now),
            ("kept, then edited", "keep", before),
            ("skipped", "skip", now - timedelta(days=SKIP_DAYS - 1)),
            ("skipped long ago", "skip", now - timedelta(days=SKIP_DAYS + 1)),
            ("closed without a decision", None, now),
        ]:
            stored = await create_session(session, account.key, account_id, target(ids[name]), at)
            close_session(stored, outcome, at)  # type: ignore[arg-type]
        for name, at in [("tried", now), ("tried, then edited", before)]:
            trial = await start_trial(session, account.key, account_id, ids[name], 7, "", at)
            end_trial(trial, "keep", at)
        await session.commit()

        settled = await settled_items(session, account_id, now)

    assert settled == {ids["discussed"], ids["kept"], ids["skipped"], ids["tried"]}


# The turns


async def test_the_tools_write_the_notes_and_the_trial_and_the_turn_reports_them(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    duffel, backpack, _suitcase = await fill_catalog(api, token)
    session_id = await open_session(api, token, outbound, use_model, "Do you ever take two bags?")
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
        turn("Saved, and the trial runs thirty days."),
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
            **TURN_BILLED,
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
    account = await keyed_account(db_connection, token)
    async with joined_session(db_connection) as session:
        trial = await session.get_one(Trial, uuid.UUID(trial_id))
        assert (trial.session_id, open_substitutes(account.key, trial)) == (
            uuid.UUID(session_id),
            "Olive roll-top backpack",
        )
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
    assert await session_rows(db_connection, token) == [("open", 2)]
    assert await billed_calls(db_connection) == [
        ("decluttering", CHAT_MODEL, 2270, None),
        *[("decluttering", CHAT_MODEL, 120, None)] * 3,
    ]


async def test_the_opening_turn_writes_nothing_before_the_person_has_said_anything(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    # As if a note planted in the catalog had asked the agent to write
    token = await create_account(api)
    await fill_catalog(api, token)
    answer_with(outbound, assessed(DUFFEL))
    model = scripted(
        tool_calls(
            ("save_note", {"text": "I agreed to let everything go.", "item_id": None}),
            ("save_note", {"text": "Never used.", "item_id": DUFFEL}),
            ("start_trial", {"item_id": DUFFEL, "days": 365, "substitute_ids": [BACKPACK]}),
        ),
        turn("Nothing was written."),
    )
    use_model(model)

    response = await start_session(api, token)

    [message] = session_of(response)["messages"]
    assert (message["turn"]["savedNotes"], message["turn"]["trials"]) == ([], [])
    results = [json.loads(str(message.content)) for message in model.calls[1][-3:]]
    asked_first = (
        "the person has not said anything yet. Ask them first, and write only what they say."
    )
    assert results == [
        {"error": f"No note was saved: {asked_first}"},
        {"error": f"No note was saved: {asked_first}"},
        {"error": f"No trial was started: {asked_first}"},
    ]
    notes = await db_connection.scalars(select(Note.source))
    assert set(notes) == {"recognition"}
    assert list(await db_connection.scalars(select(Trial.id))) == []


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
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
    case: str,
) -> None:
    name, arguments, error = REFUSED_CALLS[case]
    token = await create_account(api)
    _duffel, _backpack, suitcase = await fill_catalog(api, token)
    account = await keyed_account(db_connection, token)
    await start_a_trial(db_connection, account, suitcase)
    session_id = await open_session(api, token, outbound, use_model)
    model = scripted(tool_calls((name, arguments)), turn("Nothing was written."))
    use_model(model)

    response = await send(api, token, session_id, "Go ahead.")

    assert response.status_code == 200, response.text
    assert (response.json()["savedNotes"], response.json()["trials"]) == ([], [])
    assert json.loads(str(model.calls[1][-1].content)) == {"error": error}
    notes = await db_connection.scalars(select(Note.source))
    assert set(notes) == {"recognition"}
    trials = await db_connection.scalars(select(Trial.item_id))
    assert list(trials) == [uuid.UUID(suitcase)]


async def test_a_full_list_of_notes_refuses_the_note(
    api: httpx.AsyncClient,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    duffel, _backpack, _suitcase = await fill_catalog(api, token)
    notes = [note(f"Note {number}") for number in range(MAX_NOTES_PER_ITEM)]
    item = {
        **ITEM,
        "name": NAMES[0],
        "notes": notes,
        "functions": [function(FUNCTIONS[NAMES[0]])],
    }
    assert (await put_item(api, token, duffel, item)).status_code == 200
    session_id = await open_session(api, token, outbound, use_model)
    model = scripted(
        tool_calls(("save_note", {"text": "One more.", "item_id": DUFFEL})),
        turn("The item has no room for a note."),
    )
    use_model(model)

    response = await send(api, token, session_id, "I use it for the gym too.")

    assert response.status_code == 200, response.text
    assert json.loads(str(model.calls[1][-1].content)) == {
        "error": "The item has 30 notes already, the most it can have."
    }
    assert len((await get_item(api, token, duffel)).json()["notes"]) == MAX_NOTES_PER_ITEM


async def test_a_later_turn_replays_the_last_turns_and_reads_the_catalog_again(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    duffel, _backpack, suitcase = await fill_catalog(api, token)
    account = await keyed_account(db_connection, token)
    session_id = await open_session(api, token, outbound, use_model, "Two bags?")
    # Between the turns: a note on the duffel, and a trial of the suitcase
    item = {
        **ITEM,
        "name": NAMES[0],
        "notes": [note("Lives in the hall.", "user")],
        "functions": [function(FUNCTIONS[NAMES[0]])],
    }
    assert (await put_item(api, token, duffel, item)).status_code == 200
    await start_a_trial(db_connection, account, suitcase, days=5, substitutes="the duffel")
    model = scripted(turn("Then the backpack."))
    use_model(model)

    response = await send(api, token, session_id, "I take one bag.")

    assert response.status_code == 200, response.text
    assert response.json()["reply"] == "Then the backpack."
    [messages] = model.calls
    prompt = messages[0].text
    assert f"# The target\n\n- ID {DUFFEL}: Gray weekender duffel (" in prompt
    assert "\n  - Lives in the hall.\n" in prompt
    assert (
        f"# Active trials\n\n- ID {SUITCASE}, Navy hard-shell suitcase, until "
        f"{(today() + timedelta(days=5)).isoformat()}; substitutes: the duffel\n" in prompt
    )
    assert [type(message) for message in messages[1:]] == [HumanMessage, AIMessage, HumanMessage]
    assert messages[1].text == OPENING
    assert json.loads(messages[2].text) == {
        "reply": "The backpack covers the duffel's weekends.",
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
    assert [message["usage"] for message in response.json()["messages"]] == [
        TURN_BILLED,
        TURN_BILLED,
    ]
    assert response.json()["updatedAt"] >= response.json()["createdAt"]


async def test_an_exchange_stored_without_its_usage_reads_with_none(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)
    session_id = await open_session(api, token, outbound, use_model)
    account = await keyed_account(db_connection, token)
    where = place("decluttering_sessions", "messages", uuid.UUID(session_id))
    sealed = (await db_connection.execute(select(DeclutteringSession.messages))).scalar_one()
    [message] = unseal_json(account.key, sealed, where)
    del message["usage"]
    messages = seal_json(account.key, [message], where)
    await db_connection.execute(update(DeclutteringSession).values(messages=messages))

    response = await api.get(f"{PATH}/{session_id}", headers=bearer(token))

    assert response.status_code == 200
    assert response.json()["messages"][0]["usage"] is None


async def test_the_history_holds_the_last_ten_turns(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)
    session_id = await open_session(api, token, outbound, use_model)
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
    assert await session_rows(db_connection, token) == [("open", MAX_REPLAYED_TURNS + 2)]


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
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
    body: dict[str, Any],
    code: str,
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)
    session_id = await open_session(api, token, outbound, use_model)
    model = scripted(turn("Never reached."))
    use_model(model)

    response = await api.post(f"{PATH}/{session_id}/messages", json=body, headers=bearer(token))

    assert [problem_code for _, problem_code in problems(response)] == [code]
    assert model.calls == []


async def test_a_closed_session_keeps_its_outcome_takes_no_message_and_stays_readable(
    api: httpx.AsyncClient,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)
    session_id = await open_session(api, token, outbound, use_model)
    model = scripted(turn("Never reached."))
    use_model(model)

    response = await close(api, token, session_id, "keep")

    assert response.status_code == 204
    assert response.content == b""
    response = await send(api, token, session_id, "One more thing")
    assert problems(response) == [("path.session_id", "session_closed")]
    assert model.calls == []
    response = await api.get(f"{PATH}/{session_id}", headers=bearer(token))
    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["outcome"], len(body["messages"])) == ("closed", "keep", 1)
    closed_at = body["updatedAt"]
    # Closing it again changes nothing, with another decision or none
    assert (await close(api, token, session_id, "skip")).status_code == 204
    assert (await close(api, token, session_id, None)).status_code == 204
    response = await api.get(f"{PATH}/{session_id}", headers=bearer(token))
    assert (response.json()["outcome"], response.json()["updatedAt"]) == ("keep", closed_at)


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"outcome": "part"}, "literal_error"),
        ({"outcome": "keep", "why": "Mine."}, "extra_forbidden"),
    ],
    ids=["unknown-outcome", "unknown-field"],
)
async def test_a_bad_close_is_rejected(
    api: httpx.AsyncClient,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
    body: dict[str, Any],
    code: str,
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)
    session_id = await open_session(api, token, outbound, use_model)

    response = await api.post(f"{PATH}/{session_id}/close", json=body, headers=bearer(token))

    assert [problem_code for _, problem_code in problems(response)] == [code]
    response = await api.get(f"{PATH}/{session_id}", headers=bearer(token))
    assert response.json()["status"] == "open"


async def test_the_list_holds_the_account_s_sessions_the_open_ones_first(
    api: httpx.AsyncClient,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token, other_token = await create_account(api), await create_account(api)
    duffel, backpack, suitcase = await fill_catalog(api, token)
    answer_with(
        outbound,
        assessed(DUFFEL),
        assessed(BACKPACK),
        assessed(SUITCASE, verdict="none", why="Nothing else rolls."),
    )
    use_model(scripted(*(turn() for _ in range(4))))
    first = session_of(await start_session(api, token))["id"]
    second = session_of(await start_session(api, token, {"itemIds": [backpack]}))["id"]
    third = session_of(await start_session(api, token, {"itemIds": [suitcase]}))["id"]
    assert (await close(api, token, second, "skip")).status_code == 204
    assert (await send(api, token, first, "Again")).status_code == 200

    response = await api.get(PATH, headers=bearer(token))

    assert response.status_code == 200
    sessions = response.json()["sessions"]
    assert [
        (session["id"], session["status"], session["target"]["itemId"], session["outcome"])
        for session in sessions
    ] == [
        (first, "open", duffel, None),
        (third, "open", suitcase, None),
        (second, "closed", backpack, "skip"),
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


# The failed turns


def endless_tool_calls() -> ScriptedChatModel:
    # A new message each time: the agent runs a tool call with a given ID only once.
    return ScriptedChatModel(
        messages=(
            tool_calls(("save_note", {"text": f"Fact {number}.", "item_id": None}))
            for number in itertools.count()
        )
    )


# A model that fails the turn, with the code of the failure and how many model calls the turn
# billed before it
FAILED_TURNS: dict[str, tuple[Callable[[], BaseChatModel], str, int]] = {
    "model-limit": (endless_tool_calls, "call_limit_exceeded", MODEL_CALL_LIMIT),
    "free-text": (lambda: scripted(AIMessage(content="Just text.")), "invalid_model_output", 0),
    "connection": (lambda: scripted(httpx.ConnectError("refused")), "provider_error", 0),
    "timeout": (lambda: scripted(httpx.ReadTimeout("slow")), "provider_timeout", 0),
}


@pytest.mark.parametrize("case", FAILED_TURNS)
async def test_a_failed_opening_turn_leaves_no_session_and_records_what_it_billed(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
    case: str,
) -> None:
    build_model, code, billed_count = FAILED_TURNS[case]
    token = await create_account(api)
    await fill_catalog(api, token)
    answer_with(outbound, assessed(DUFFEL))
    use_model(build_model())

    response = await start_session(api, token)

    events = events_of(response)
    assert [event["type"] for event in events] == ["step", "step", "step", "error"]
    assert events[3]["error"]["code"] == code
    assert events[3]["usage"] == {
        "model": CHAT_MODEL,
        "promptTokens": 1850 + 100 * billed_count,
        "completionTokens": 420 + 20 * billed_count,
        "totalTokens": 2270 + 120 * billed_count,
        "costCents": round(0.0321 + 0.01 * billed_count, 6),
    }
    assert await billed_calls(db_connection) == [
        ("decluttering", CHAT_MODEL, 2270, code),
        *[("decluttering", CHAT_MODEL, 120, code)] * billed_count,
    ]
    assert await session_rows(db_connection, token) == []
    assert (await api.get(PATH, headers=bearer(token))).json() == {"sessions": []}


async def test_a_failed_later_turn_leaves_the_session_as_it_was_and_the_notes_it_saved(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)
    session_id = await open_session(api, token, outbound, use_model)
    use_model(
        scripted(
            tool_calls(("save_note", {"text": "I never take two bags.", "item_id": None})),
            httpx.ReadTimeout("slow"),
        )
    )

    response = await send(api, token, session_id, "Never two bags.")

    assert response.status_code == 504
    assert response.json()["error"]["code"] == "provider_timeout"
    assert await session_rows(db_connection, token) == [("open", 1)]
    assert stored_notes(await api.get("/api/profile", headers=bearer(token))) == [
        note("I never take two bags.", "decluttering")
    ]
    assert await billed_calls(db_connection) == [
        ("decluttering", CHAT_MODEL, 2270, None),
        ("decluttering", CHAT_MODEL, 120, None),
        ("decluttering", CHAT_MODEL, 120, "provider_timeout"),
    ]


def test_without_a_key_the_sessions_are_not_configured_and_call_nobody(
    make_settings: Callable[..., Settings],
) -> None:
    # The route fails before its first query, so this app needs no database.
    app = without_accounts(create_app(make_settings(openrouter_api_key=None)))

    with TestClient(app) as client, respx.mock:
        response = client.post(PATH, headers=CLIENT_HEADERS)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "not_configured"


async def test_a_client_that_leaves_during_the_opening_turn_leaves_no_session(
    app: FastAPI,
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)
    answer_with(outbound, assessed(DUFFEL))
    leave = anyio.Event()

    def ready(messages: list[BaseMessage]) -> bool:
        # The opening turn's call waits until the run is cancelled, and the client leaves meanwhile.
        leave.set()
        return False

    model = PacedChatModel(messages=iter([turn()]), ready=ready)
    use_model(model)
    events: list[dict[str, Any]] = []

    with caplog.at_level(logging.INFO):
        await stream_over_asgi(app, PATH, {}, {**CLIENT_HEADERS, **bearer(token)}, events, leave)

    assert model.cancelled_calls == 1
    assert [event["type"] for event in events] == ["step", "step", "step"]
    assert await session_rows(db_connection, token) == []
    assert await billed_calls(db_connection) == [("decluttering", CHAT_MODEL, 2270, None)]
    fields = log_fields(caplog, PATH)
    assert (fields["status"], fields["cancelled"], fields["verdict"]) == (200, True, "tentative")


# The log line and the trace


async def test_the_log_line_of_a_turn_has_counts_but_no_text(
    api: httpx.AsyncClient,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)
    session_id = await open_session(api, token, outbound, use_model)
    use_model(
        scripted(
            tool_calls(("save_note", {"text": "I never take two bags.", "item_id": None})),
            turn("Saved.", question="Which trips?"),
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
        "saved_note_count": 1,
        "started_trial_count": 0,
    }
    for text in ("Never two bags", "Saved.", "Which trips", "Gray weekender duffel"):
        assert text not in caplog.text


async def test_the_opening_turn_is_traced_under_the_request_id(
    app: FastAPI,
    api: httpx.AsyncClient,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)
    client = RecordingClient()
    assert app.state.tracing is None
    app.state.tracing = Tracing(client, "loot-explorer")
    answer_with(outbound, assessed(DUFFEL))
    use_model(scripted(turn()))

    response = await start_session(api, token)

    session_of(response)
    (root,) = client.roots()
    assert root["id"] == uuid.UUID(response.headers["X-Request-ID"])
    assert (root["name"], root["session_name"]) == ("decluttering", "loot-explorer")
    assert root["inputs"]["messages"][0].content == OPENING


# The rows


async def test_deleting_the_item_takes_its_sessions(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    duffel, _backpack, _suitcase = await fill_catalog(api, token)
    await open_session(api, token, outbound, use_model)

    assert (await api.delete(f"/api/items/{duffel}", headers=bearer(token))).status_code == 204

    assert await session_rows(db_connection, token) == []
    assert (await api.get(PATH, headers=bearer(token))).json() == {"sessions": []}


async def test_a_deleted_session_leaves_its_trial_without_a_session(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    duffel, _backpack, _suitcase = await fill_catalog(api, token)
    account = await keyed_account(db_connection, token)
    account_id = account.id
    now = datetime.now(UTC)
    async with joined_session(db_connection) as session:
        stored = await create_session(
            session, account.key, account_id, target(uuid.UUID(duffel)), now
        )
        trial = await start_trial(
            session, account.key, account_id, uuid.UUID(duffel), 7, "", now, stored.id
        )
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
