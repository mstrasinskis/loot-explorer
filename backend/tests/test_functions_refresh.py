"""POST /api/functions/refresh on the test database, against a mocked OpenRouter: the calls the
refresh makes, the functions it writes and embeds, the items it skips, the person's functions it
keeps, an item edited during its call, the usage records, the error that ends a run, and the
account scope."""

import json
import logging
import uuid
from collections.abc import Callable
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.catalog.fields import CATEGORY_LABELS
from app.config import Settings
from app.functions.extraction import (
    EXTRACTION_PROMPT,
    EXTRACTION_TUNINGS,
    OUTPUT_SCHEMA_NAME,
    build_request_body,
)
from app.llm.tuning import Tuning
from app.main import create_app
from app.models import UsageRecord
from app.search.template import text_hash
from tests.conftest import bearer, create_account, without_accounts
from tests.helpers import (
    CHAT_MODEL,
    CLIENT_HEADERS,
    EMBEDDING_MODEL,
    LOCAL_URL,
    OPENROUTER_URL,
    completion,
)
from tests.items import ITEM, function, get_item, new_id, note, put_item
from tests.vectors import account_of, change_vectors, function_vectors

pytestmark = pytest.mark.anyio

PATH = "/api/functions/refresh"
TOTE = ITEM["name"]
KETTLE = "Electric kettle"
# The functions the model names, by the item's name
ANSWERS: dict[str, list[str]] = {
    TOTE: ["carries groceries", "holds a laptop"],
    KETTLE: ["boils water"],
}
TOTE_TEXT = (
    f"Name: {TOTE}\nCategory: {CATEGORY_LABELS['bags']}\nColor: beige\n"
    "Note: Natural canvas shopping tote with long handles"
)

# What two calls bill in all
BILLED_TWICE = {
    "model": CHAT_MODEL,
    "promptTokens": 3700,
    "completionTokens": 840,
    "totalTokens": 4540,
    "costCents": 0.0642,
}


def item_text(request: httpx.Request) -> str:
    return json.loads(request.content)["messages"][1]["content"]


def answer_by_name(request: httpx.Request) -> httpx.Response:
    """The model's answer for the item whose text the request holds."""
    name = item_text(request).splitlines()[0].removeprefix("Name: ")
    return httpx.Response(200, json=completion({"functions": ANSWERS[name]}))


def mock_model(side_effect: Any = answer_by_name) -> respx.Route:
    return respx.post(OPENROUTER_URL).mock(side_effect=side_effect)


def kettle(**changes: Any) -> dict[str, Any]:
    return {
        **ITEM,
        "name": KETTLE,
        "category": "kitchen",
        "colors": ["white"],
        "notes": [note("A white kettle with a glass window")],
        **changes,
    }


async def fill_catalog(
    api: httpx.AsyncClient, token: str, tote: dict[str, Any] | None = None
) -> tuple[str, str]:
    """The tote, with a function from the recognition unless given, and the kettle, in the
    order of their IDs."""
    tote_id, kettle_id = sorted(new_id() for _ in range(2))
    tote = tote or {**ITEM, "functions": [function("carries groceries")]}
    assert (await put_item(api, token, tote_id, tote)).status_code == 201
    assert (await put_item(api, token, kettle_id, kettle())).status_code == 201
    return tote_id, kettle_id


def events_of(response: httpx.Response) -> list[dict[str, Any]]:
    """The data of each event of the run's stream, in order."""
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    return [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]


def item_event(index: int, total: int, item_id: str, name: str, outcome: str, count: int) -> dict:
    return {
        "type": "item",
        "index": index,
        "total": total,
        "itemId": item_id,
        "name": name,
        "outcome": outcome,
        "functionCount": count,
    }


async def run(api: httpx.AsyncClient, token: str) -> list[dict[str, Any]]:
    with respx.mock:
        mock_model()
        response = await api.post(PATH, headers=bearer(token))
    return events_of(response)


async def functions_of(api: httpx.AsyncClient, token: str, item_id: str) -> list[tuple[str, str]]:
    """The item's functions as the API lists them, each with its source."""
    response = await get_item(api, token, item_id)
    assert response.status_code == 200
    return [(entry["text"], entry["source"]) for entry in response.json()["functions"]]


async def stored_functions(
    db_connection: AsyncConnection, token: str, item_id: str
) -> list[tuple[str, bytes | None, bool, str | None]]:
    """The item's functions: the text, the hash, whether a vector is there, and the vector's
    model."""
    account = await account_of(db_connection, token)
    return [
        (row["text"], row["source_hash"], row["embedding"] is not None, row["embedding_model"])
        for row in await function_vectors(db_connection, account, uuid.UUID(item_id))
    ]


async def model_calls(db_connection: AsyncConnection) -> list[tuple[str, int, str | None]]:
    """The usage records of the refresh's model calls, in order."""
    rows = await db_connection.execute(
        select(UsageRecord.model, UsageRecord.total_tokens, UsageRecord.error_code)
        .where(UsageRecord.kind == "functions")
        .order_by(UsageRecord.id)
    )
    return [tuple(row) for row in rows]


def embedded_texts(embeddings_route: respx.Route) -> list[list[str]]:
    return [json.loads(call.request.content)["input"] for call in embeddings_route.calls]


def log_fields(caplog: pytest.LogCaptureFixture) -> dict[str, Any]:
    """The fields of the request log line of the test's one refresh."""
    lines = [
        json.loads(record.getMessage().removeprefix("request "))
        for record in caplog.records
        if record.name == "app.main"
    ]
    [fields] = [line for line in lines if line["path"] == PATH]
    return fields


async def test_a_run_asks_the_model_for_each_item_writes_its_functions_and_embeds_them(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    tote_id, kettle_id = await fill_catalog(api, token)
    embeddings_route.reset()

    with respx.mock, caplog.at_level(logging.INFO):
        route = mock_model()
        response = await api.post(PATH, headers=bearer(token))

    assert events_of(response) == [
        item_event(1, 2, tote_id, TOTE, "generated", 2),
        item_event(2, 2, kettle_id, KETTLE, "generated", 1),
        {
            "type": "done",
            "total": 2,
            "generated": 2,
            "current": 0,
            "changed": 0,
            "usage": BILLED_TWICE,
        },
    ]
    sent = json.loads(route.calls[0].request.content)
    assert sent["model"] == CHAT_MODEL
    assert sent["reasoning"] == {"effort": "low"}
    assert sent["max_tokens"] == 4096
    assert sent["provider"] == {"require_parameters": True}
    assert sent["response_format"]["json_schema"]["name"] == OUTPUT_SCHEMA_NAME
    assert sent["response_format"]["json_schema"]["strict"] is True
    assert sent["messages"] == [
        {"role": "system", "content": EXTRACTION_PROMPT},
        {"role": "user", "content": TOTE_TEXT},
    ]
    # The function the recognition wrote keeps its row and its source, as a save keeps one.
    assert await functions_of(api, token, tote_id) == [
        ("carries groceries", "recognition"),
        ("holds a laptop", "refresh"),
    ]
    assert await functions_of(api, token, kettle_id) == [("boils water", "refresh")]
    digest = text_hash(TOTE_TEXT)
    assert await stored_functions(db_connection, token, tote_id) == [
        ("carries groceries", digest, True, EMBEDDING_MODEL),
        ("holds a laptop", digest, True, EMBEDDING_MODEL),
    ]
    # The tote's first function was embedded at its save, so only the new ones are embedded.
    assert embedded_texts(embeddings_route) == [["holds a laptop"], ["boils water"]]
    assert await model_calls(db_connection) == [(CHAT_MODEL, 2270, None), (CHAT_MODEL, 2270, None)]
    fields = log_fields(caplog)
    assert (fields["item_count"], fields["generated"], fields["model_call_count"]) == (2, 2, 2)
    assert "error_code" not in fields


def test_a_model_with_a_tuning_of_its_own_is_asked_with_its_prompt_at_its_effort(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(
        EXTRACTION_TUNINGS,
        "another/model",
        Tuning(prompt="Another prompt.", reasoning_effort="high"),
    )

    own = build_request_body("another/model", TOTE_TEXT)
    of_the_default = build_request_body("a-third/model", TOTE_TEXT)

    assert own["messages"] == [
        {"role": "system", "content": "Another prompt."},
        {"role": "user", "content": TOTE_TEXT},
    ]
    assert own["reasoning"] == {"effort": "high"}
    # A model without a tuning is asked with the default model's prompt, at its own effort.
    assert of_the_default["messages"] == [
        {"role": "system", "content": EXTRACTION_PROMPT},
        {"role": "user", "content": TOTE_TEXT},
    ]
    assert "reasoning" not in of_the_default


async def test_a_second_run_skips_the_items_whose_text_the_model_read_and_asks_for_an_edited_one(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    tote_id, kettle_id = await fill_catalog(api, token)
    await run(api, token)
    edited = kettle(notes=[note("A white kettle with a glass window"), note("Holds 1.7 l")])
    assert (await put_item(api, token, kettle_id, edited)).status_code == 200

    with respx.mock:
        route = mock_model()
        response = await api.post(PATH, headers=bearer(token))

    assert events_of(response)[:2] == [
        item_event(1, 2, tote_id, TOTE, "current", 2),
        item_event(2, 2, kettle_id, KETTLE, "generated", 1),
    ]
    assert events_of(response)[2]["generated"] == 1
    assert events_of(response)[2]["current"] == 1
    assert [item_text(call.request).splitlines()[0] for call in route.calls] == [f"Name: {KETTLE}"]
    assert len(await model_calls(db_connection)) == 3


async def test_the_run_keeps_the_functions_the_person_wrote_and_replaces_the_rest(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    tote = {
        **ITEM,
        "functions": [function("shades from the sun"), function("holds keys", "user")],
    }
    tote_id, _ = await fill_catalog(api, token, tote)

    events = await run(api, token)

    assert events[0] == item_event(1, 2, tote_id, TOTE, "generated", 3)
    assert await functions_of(api, token, tote_id) == [
        ("holds keys", "user"),
        ("carries groceries", "refresh"),
        ("holds a laptop", "refresh"),
    ]
    # The person's function carries no hash: it is theirs, not the model's reading.
    rows = await stored_functions(db_connection, token, tote_id)
    assert [(text, digest is None) for text, digest, _, _ in rows] == [
        ("holds keys", True),
        ("carries groceries", False),
        ("holds a laptop", False),
    ]


async def test_an_item_edited_during_its_call_keeps_its_functions_until_the_next_run(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    _tote_id, kettle_id = await fill_catalog(api, token)
    edited = kettle(
        notes=[note("A white kettle with a glass window"), note("Holds 1.7 l")],
        functions=[function("heats water")],
    )

    async def edit_the_kettle_during_its_call(request: httpx.Request) -> httpx.Response:
        if item_text(request).startswith(f"Name: {KETTLE}"):
            assert (await put_item(api, token, kettle_id, edited)).status_code == 200
        return answer_by_name(request)

    with respx.mock:
        mock_model(edit_the_kettle_during_its_call)
        response = await api.post(PATH, headers=bearer(token))

    assert events_of(response)[1:] == [
        item_event(2, 2, kettle_id, KETTLE, "changed", 1),
        {
            "type": "done",
            "total": 2,
            "generated": 1,
            "current": 0,
            "changed": 1,
            "usage": BILLED_TWICE,
        },
    ]
    assert await functions_of(api, token, kettle_id) == [("heats water", "recognition")]
    assert [
        digest for _, digest, _, _ in await stored_functions(db_connection, token, kettle_id)
    ] == [None]
    # The next run reads the edit.
    assert (await run(api, token))[1] == item_event(2, 2, kettle_id, KETTLE, "generated", 1)
    assert await functions_of(api, token, kettle_id) == [("boils water", "refresh")]


async def test_a_current_item_whose_functions_lack_a_vector_gets_them(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    token = await create_account(api)
    _, kettle_id = await fill_catalog(api, token)
    await run(api, token)
    account = await account_of(db_connection, token)
    await change_vectors(
        db_connection, account, uuid.UUID(kettle_id), lambda vectors: vectors.functions.clear()
    )
    embeddings_route.reset()

    with respx.mock:
        route = mock_model()
        events = events_of(await api.post(PATH, headers=bearer(token)))

    assert [event["outcome"] for event in events[:2]] == ["current", "current"]
    assert not route.calls
    assert embedded_texts(embeddings_route) == [["boils water"]]
    rows = await stored_functions(db_connection, token, kettle_id)
    assert [(text, vector, model) for text, _, vector, model in rows] == [
        ("boils water", True, EMBEDDING_MODEL)
    ]


async def test_the_answer_is_cleaned_to_the_item_api_limits(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    tote_id = new_id()
    assert (await put_item(api, token, tote_id, ITEM)).status_code == 201
    untidy = [
        " boils\n water ",
        "boils water",
        "",
        "x" * 150,
        *(f"function {i}" for i in range(12)),
    ]

    with respx.mock:
        mock_model(lambda request: httpx.Response(200, json=completion({"functions": untidy})))
        events = events_of(await api.post(PATH, headers=bearer(token)))

    assert events[0]["functionCount"] == 10
    assert [text for text, _ in await functions_of(api, token, tote_id)] == [
        "boils water",
        "x" * 100,
        *(f"function {i}" for i in range(8)),
    ]


async def test_a_failed_call_ends_the_run_with_an_error_event_and_records_what_it_billed(
    api: httpx.AsyncClient, db_connection: AsyncConnection, caplog: pytest.LogCaptureFixture
) -> None:
    token = await create_account(api)
    tote_id, kettle_id = await fill_catalog(api, token)

    def fail_on_the_kettle(request: httpx.Request) -> httpx.Response:
        if item_text(request).startswith(f"Name: {KETTLE}"):
            return httpx.Response(200, json=completion("not json"))
        return answer_by_name(request)

    with respx.mock, caplog.at_level(logging.INFO):
        mock_model(fail_on_the_kettle)
        response = await api.post(PATH, headers=bearer(token))

    assert events_of(response) == [
        item_event(1, 2, tote_id, TOTE, "generated", 2),
        {
            "type": "error",
            "error": {
                "code": "invalid_model_output",
                "message": "The model output is not valid JSON.",
                "details": None,
            },
            "usage": BILLED_TWICE,
        },
    ]
    # The tote keeps what the run wrote; the kettle has nothing yet.
    assert len(await functions_of(api, token, tote_id)) == 2
    assert await functions_of(api, token, kettle_id) == []
    assert await model_calls(db_connection) == [
        (CHAT_MODEL, 2270, None),
        (CHAT_MODEL, 2270, "invalid_model_output"),
    ]
    fields = log_fields(caplog)
    assert (fields["error_code"], fields["generated"], fields["model_call_count"]) == (
        "invalid_model_output",
        1,
        1,
    )


async def test_the_run_covers_only_the_accounts_items(api: httpx.AsyncClient) -> None:
    token, other = await create_account(api), await create_account(api)
    tote_id, kettle_id = await fill_catalog(api, token)
    other_tote = new_id()
    assert (await put_item(api, other, other_tote, ITEM)).status_code == 201

    events = await run(api, token)

    assert [event["itemId"] for event in events[:-1]] == [tote_id, kettle_id]
    assert events[-1]["total"] == 2
    assert await functions_of(api, other, other_tote) == []


async def test_an_empty_catalog_ends_at_once(api: httpx.AsyncClient) -> None:
    token = await create_account(api)

    with respx.mock:
        route = mock_model()
        events = events_of(await api.post(PATH, headers=bearer(token)))

    assert events == [
        {"type": "done", "total": 0, "generated": 0, "current": 0, "changed": 0, "usage": None}
    ]
    assert not route.calls


def test_without_a_key_the_refresh_is_not_configured_and_calls_nobody(
    make_settings: Callable[..., Settings],
) -> None:
    # The route fails before its first query, so this app needs no database.
    app = without_accounts(create_app(make_settings(openrouter_api_key=None)))

    # With no route mocked, any request would fail the test.
    with TestClient(app, base_url=LOCAL_URL) as client, respx.mock:
        response = client.post(PATH, headers=CLIENT_HEADERS)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "not_configured"


def test_without_a_key_a_request_without_a_token_is_still_unauthorized(
    make_settings: Callable[..., Settings],
) -> None:
    # The token check comes first, so a stranger cannot tell whether the server has a key.
    app = create_app(make_settings(openrouter_api_key=None))

    with TestClient(app, base_url=LOCAL_URL) as client, respx.mock:
        response = client.post(PATH, headers=CLIENT_HEADERS)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"
