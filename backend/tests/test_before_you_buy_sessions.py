"""The Before you buy sessions on the test database, with a scripted model: the start with the
search for the items near the thing, the photo's thumbnail and the usage records, the later turns
with the replay and the catalog as it is now, the knowledge base, the close, the bodies and the
sessions the routes reject, the failed turns, the log line, the trace, the account scope, and the
grounding check."""

import base64
import io
import itertools
import json
import logging
import re
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial
from typing import Any

import anyio
import httpx
import pytest
import respx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.assistant.tools import Trace
from app.before_you_buy.agent import (
    MODEL_CALL_LIMIT,
    OPENING,
    Turn,
    get_before_you_buy_model,
    ground,
)
from app.before_you_buy.prompt import RULES
from app.before_you_buy.sessions import session_messages
from app.catalog.handles import handle
from app.catalog.photos import THUMBNAIL_SIZE
from app.config import Settings
from app.knowledge.search import KnowledgeResult, search_by_vector
from app.knowledge.store import get_knowledge_store
from app.llm.embeddings import OpenRouterEmbeddings
from app.main import create_app
from app.models import BeforeYouBuySession, UsageRecord
from tests.assistant import (
    PacedChatModel,
    ScriptedChatModel,
    as_chat_model,
    ingest_fixture_library,
    scripted,
    tool_calls,
)
from tests.conftest import bearer, create_account, db_session, without_accounts
from tests.helpers import (
    CHAT_MODEL,
    CLIENT_HEADERS,
    EMBEDDING_MODEL,
    EMBEDDING_USAGE,
    LOCAL_URL,
    embed_each_text,
    stream_over_asgi,
)
from tests.items import ITEM, new_id, note, put_item
from tests.knowledge import FAKE_EMBEDDINGS
from tests.photos import jpeg
from tests.tracing import RecordingClient, tracing_through

pytestmark = pytest.mark.anyio

PATH = "/api/before-you-buy/sessions"
THING = {
    "name": "Black rain jacket",
    "notes": ["A light waterproof jacket.", "Packs into its own pocket."],
    "functions": ["keeps rain off"],
    "category": "clothing",
    "colors": ["black"],
    "purchasePrice": 89,
}
# What one scripted model call bills
BILLED = {
    "model": CHAT_MODEL,
    "promptTokens": 100,
    "completionTokens": 20,
    "totalTokens": 120,
    "costCents": 0.01,
}
# The items of fill_catalog(), numbered in this order: the models cite them by their handles
NAMES = ["Navy shell jacket", "Green windbreaker", "Canvas tote bag"]
SHELL, WINDBREAKER, TOTE = (handle(number) for number in (1, 2, 3))


@pytest.fixture
def use_model(app: FastAPI) -> Callable[[BaseChatModel], None]:
    """Give the app a model of the test's for the sessions, and no knowledge-base store, which
    only the knowledge-base search needs. A test that searches it overrides the store again."""
    app.dependency_overrides[get_knowledge_store] = lambda: None

    def use(model: BaseChatModel) -> None:
        app.dependency_overrides[get_before_you_buy_model] = lambda: as_chat_model(model)

    return use


def today() -> str:
    return datetime.now(UTC).date().isoformat()


def turn(
    reply: str = "You own a shell jacket already.",
    item_ids: list[str] | None = None,
    chunk_ids: list[str] | None = None,
    question: str | None = "What would it do that the shell doesn't?",
) -> AIMessage:
    """A model call that gives the turn."""
    arguments = {
        "reply": reply,
        "item_ids": item_ids or [],
        "chunk_ids": chunk_ids or [],
        "question": question,
    }
    return tool_calls(("Turn", arguments))


async def fill_catalog(api: httpx.AsyncClient, token: str) -> list[str]:
    """The items of NAMES, saved and embedded in their order, which numbers them."""
    ids = []
    for name in NAMES:
        item_id = new_id()
        category = "bags" if "bag" in name else "clothing"
        item = {**ITEM, "name": name, "category": category, "notes": [note(f"About {name}.")]}
        assert (await put_item(api, token, item_id, item)).status_code == 201
        ids.append(item_id)
    return ids


def photo_url(content: bytes, mime_type: str = "image/jpeg") -> str:
    return f"data:{mime_type};base64,{base64.b64encode(content).decode('ascii')}"


async def start(
    api: httpx.AsyncClient, token: str, thing: dict[str, Any] = THING, photo: str | None = None
) -> httpx.Response:
    body: dict[str, Any] = {"thing": thing}
    if photo is not None:
        body["photo"] = photo
    return await api.post(PATH, json=body, headers=bearer(token))


async def send(api: httpx.AsyncClient, token: str, session_id: str, text: str) -> httpx.Response:
    return await api.post(
        f"{PATH}/{session_id}/messages", json={"text": text}, headers=bearer(token)
    )


async def close(
    api: httpx.AsyncClient, token: str, session_id: str, outcome: str
) -> httpx.Response:
    return await api.post(
        f"{PATH}/{session_id}/close", json={"outcome": outcome}, headers=bearer(token)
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
    async with db_session(db_connection) as session:
        rows = await session.scalars(
            select(BeforeYouBuySession).order_by(BeforeYouBuySession.created_at)
        )
        return [(row.status, len(session_messages(row))) for row in rows]


def log_fields(caplog: pytest.LogCaptureFixture, path: str) -> dict[str, Any]:
    lines = [
        json.loads(record.getMessage().removeprefix("request "))
        for record in caplog.records
        if record.name == "app.main"
    ]
    [fields] = [line for line in lines if line["path"] == path]
    return fields


def problems(response: httpx.Response) -> list[tuple[str, str]]:
    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "invalid_request"
    return [(problem["field"], problem["code"]) for problem in response.json()["error"]["details"]]


async def test_a_start_finds_the_items_near_the_thing_and_runs_the_opening_turn(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    shell, _windbreaker, _tote = await fill_catalog(api, token)
    embeddings_route.mock(side_effect=partial(embed_each_text, usage=EMBEDDING_USAGE))
    embedded_before = len(embeddings_route.calls)
    model = scripted(turn(item_ids=[SHELL]))
    use_model(model)

    response = await start(api, token)

    assert response.status_code == 201, response.text
    body = response.json()
    session_id = body.pop("id")
    created_at, updated_at = body.pop("createdAt"), body.pop("updatedAt")
    # The model call and the thing's embedding
    usage = {**BILLED, "promptTokens": 112, "totalTokens": 132, "costCents": 0.010024}
    assert body == {
        "status": "open",
        "outcome": None,
        "thing": THING,
        "thumbnail": None,
        "messages": [
            {
                "text": OPENING,
                "turn": {
                    "reply": "You own a shell jacket already.",
                    "itemIds": [shell],
                    "sources": [],
                    "question": "What would it do that the shell doesn't?",
                },
                "usage": usage,
            }
        ],
        "usage": usage,
    }
    # The opening turn takes its time after the session takes its own
    assert created_at <= updated_at
    # The thing was embedded as a document, from the text of an item's embedding
    [embedding_call] = embeddings_route.calls[embedded_before:]
    sent = json.loads(embedding_call.request.content)
    assert sent["input"] == [
        "Name: Black rain jacket\nCategory: Clothing\nColor: black\n"
        "Note: A light waterproof jacket.\nNote: Packs into its own pocket."
    ]
    assert sent["input_type"] == "document"
    # The prompt holds the thing and every item near it, the vectors being equal, by name
    [messages] = model.calls
    assert isinstance(messages[0], SystemMessage)
    prompt = messages[0].text
    assert prompt.startswith(RULES)
    assert "# The thing\n\n**Black rain jacket**\n\n- Category: clothing\n" in prompt
    # The age and the cost per use move with the day the test runs
    assert re.search(
        rf"# What they own like it\n\n- ID {TOTE}: Canvas tote bag \(bags; beige; used weekly; "
        r"bought \d+ \w+ ago for \$12, upkeep \$0 a year; about \$\d+\.\d\d per use so far\)\n"
        rf"  - About Canvas tote bag\.\n- ID {WINDBREAKER}: Green windbreaker \(",
        prompt,
    )
    assert f"- ID {SHELL}: Navy shell jacket (" in prompt
    assert prompt.endswith(f"Nothing is known about the person.\n\nToday is {today()}.\n")
    assert [(type(message), message.text) for message in messages[1:]] == [(HumanMessage, OPENING)]
    assert model.tool_names == ["search_catalog", "list_catalog", "search_knowledge_base", "Turn"]
    assert await billed_calls(db_connection) == [
        ("embedding", EMBEDDING_MODEL, 12, None),
        ("before_you_buy", CHAT_MODEL, 120, None),
    ]
    # The session reads back with the exchange's usage, without the request's
    response = await api.get(f"{PATH}/{session_id}", headers=bearer(token))
    assert response.status_code == 200
    stored = response.json()
    assert "usage" not in stored
    assert stored["messages"] == body["messages"]
    assert await session_rows(db_connection) == [("open", 1)]
    # The row holds the thing and the turn as JSON.
    row = (
        await db_connection.execute(select(BeforeYouBuySession.thing, BeforeYouBuySession.messages))
    ).one()
    assert row.thing["name"] == "Black rain jacket"
    assert [message["turn"]["reply"] for message in row.messages] == [
        "You own a shell jacket already."
    ]


async def test_a_photo_leaves_a_thumbnail_and_a_thing_from_the_chat_needs_none(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    use_model(scripted(turn(), turn()))

    response = await start(api, token, photo=photo_url(jpeg(1200, 600)))

    assert response.status_code == 201, response.text
    thumbnail = response.json()["thumbnail"]
    assert thumbnail.startswith("data:image/jpeg;base64,")
    image = Image.open(
        io.BytesIO(base64.b64decode(thumbnail.removeprefix("data:image/jpeg;base64,")))
    )
    assert (image.format, image.size) == ("JPEG", (THUMBNAIL_SIZE, THUMBNAIL_SIZE // 2))
    # The row holds the thumbnail's JPEG.
    stored = await db_connection.scalar(
        select(BeforeYouBuySession.thumbnail).where(BeforeYouBuySession.thumbnail.is_not(None))
    )
    assert stored is not None and stored.startswith(b"\xff\xd8")
    # A thing from the chat, with only a name and a category
    thing = {"name": "Espresso machine", "category": "kitchen"}
    response = await start(api, token, thing)
    assert response.status_code == 201, response.text
    assert (response.json()["thing"], response.json()["thumbnail"]) == (
        {**thing, "notes": [], "functions": [], "colors": [], "purchasePrice": None},
        None,
    )


async def test_a_photo_that_is_no_image_is_refused_before_any_call(
    api: httpx.AsyncClient,
    embeddings_route: respx.Route,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    model = scripted(turn())
    use_model(model)
    embedded_before = len(embeddings_route.calls)

    for content in (b"plain text, not an image", b"\xff\xd8\xff\xe0" + bytes(24)):
        response = await start(api, token, photo=photo_url(content))

        assert response.status_code == 415, content
        assert response.json()["error"]["code"] == "unsupported_image"
    assert model.calls == []
    assert len(embeddings_route.calls) == embedded_before


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({}, [("body.thing", "missing")]),
        ({"thing": {**THING, "name": " "}}, [("body.thing.name", "blank")]),
        ({"thing": {**THING, "name": "x" * 201}}, [("body.thing.name", "string_too_long")]),
        ({"thing": {**THING, "category": "toys"}}, [("body.thing.category", "literal_error")]),
        (
            {"thing": {**THING, "colors": ["black", "black"]}},
            [("body.thing.colors", "duplicate_color")],
        ),
        (
            {"thing": {**THING, "colors": ["black", "white", "red", "blue"]}},
            [("body.thing.colors", "too_long")],
        ),
        (
            {"thing": {**THING, "purchasePrice": -1}},
            [("body.thing.purchasePrice", "greater_than_equal")],
        ),
        ({"thing": {**THING, "functions": [" "]}}, [("body.thing.functions.0", "blank_function")]),
        ({"thing": {**THING, "functions": ["f"] * 11}}, [("body.thing.functions", "too_long")]),
        ({"thing": {**THING, "size": "M"}}, [("body.thing.size", "extra_forbidden")]),
        ({"thing": THING, "photo": "not a data URL"}, [("body.photo", "invalid_photo")]),
        ({"thing": THING, "photo": "data:image/png;base64,***"}, [("body.photo", "invalid_photo")]),
        ({"thing": THING, "photo": "data:image/png;base64,"}, [("body.photo", "invalid_photo")]),
        ({"thing": THING, "model": "gpt"}, [("body.model", "extra_forbidden")]),
    ],
)
async def test_a_bad_start_is_rejected_before_any_call(
    api: httpx.AsyncClient,
    embeddings_route: respx.Route,
    use_model: Callable[[BaseChatModel], None],
    body: dict[str, Any],
    expected: list[tuple[str, str]],
) -> None:
    token = await create_account(api)
    model = scripted(turn())
    use_model(model)

    response = await api.post(PATH, json=body, headers=bearer(token))

    assert problems(response) == expected
    assert model.calls == []
    assert embeddings_route.calls == []


async def test_a_later_turn_replays_the_turns_and_reads_the_items_as_they_are_now(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    shell, windbreaker, _tote = await fill_catalog(api, token)
    use_model(scripted(turn(item_ids=[SHELL, WINDBREAKER])))
    response = await start(api, token)
    assert response.status_code == 201, response.text
    session_id = response.json()["id"]
    # The shell is renamed, and the windbreaker deleted.
    renamed = {**ITEM, "name": "Navy hooded shell", "category": "clothing"}
    assert (await put_item(api, token, shell, renamed)).status_code == 200
    response = await api.delete(f"/api/items/{windbreaker}", headers=bearer(token))
    assert response.status_code == 204
    model = scripted(
        turn("The shell has a hood too.", item_ids=[SHELL, WINDBREAKER, "bogus"], question=None)
    )
    use_model(model)

    response = await send(api, token, session_id, "Mine is worn out.")

    assert response.status_code == 200, response.text
    assert response.json() == {
        "reply": "The shell has a hood too.",
        # The windbreaker is gone, so its handle is known no more.
        "itemIds": [shell],
        "sources": [],
        "question": None,
        "usage": BILLED,
    }
    [messages] = model.calls
    prompt = messages[0].text
    assert f"- ID {SHELL}: Navy hooded shell (" in prompt
    assert "Green windbreaker" not in prompt
    # The history names the items by their handles, and the deleted one by its ID.
    assert [(type(message), message.text) for message in messages[1:]] == [
        (HumanMessage, OPENING),
        (
            AIMessage,
            json.dumps(
                {
                    "reply": "You own a shell jacket already.",
                    "item_ids": [SHELL, windbreaker],
                    "question": "What would it do that the shell doesn't?",
                }
            ),
        ),
        (HumanMessage, "Mine is worn out."),
    ]
    assert await session_rows(db_connection) == [("open", 2)]
    response = await api.get(f"{PATH}/{session_id}", headers=bearer(token))
    assert [message["text"] for message in response.json()["messages"]] == [
        OPENING,
        "Mine is worn out.",
    ]
    # Each exchange keeps what its request billed.
    assert [message["usage"] for message in response.json()["messages"]] == [BILLED, BILLED]


async def test_the_turn_draws_on_the_knowledge_base_and_cites_its_sources(
    app: FastAPI,
    api: httpx.AsyncClient,
    db_engine: AsyncEngine,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    question = "How long should I wait before buying?"
    async with httpx.AsyncClient() as http_client:
        embeddings = OpenRouterEmbeddings(http_client, make_settings())
        store = await ingest_fixture_library(db_engine, embeddings, embeddings_route)
        app.dependency_overrides[get_knowledge_store] = lambda: store
        [chunk] = await search_by_vector(store, question, FAKE_EMBEDDINGS.embed_query(question), 1)
        model = scripted(
            tool_calls(("search_knowledge_base", {"question": question})),
            # The first chunk of the search, which the turn names C1
            turn("Wait a few days first.", chunk_ids=["C1"]),
        )
        use_model(model)

        response = await start(api, token)

    assert response.status_code == 201, response.text
    [message] = response.json()["messages"]
    assert message["turn"]["sources"] == [
        {
            "chunkId": str(chunk.chunk_id),
            "documentPath": chunk.document_path,
            "title": chunk.title,
            "sectionPath": chunk.section_path,
        }
    ]
    # The empty catalog says so in the prompt.
    assert "Nothing: their catalog holds no item near it." in model.calls[0][0].text


async def test_a_closed_session_takes_no_message_and_keeps_its_first_decision(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    model = scripted(turn())
    use_model(model)
    response = await start(api, token)
    assert response.status_code == 201, response.text
    session_id, updated_at = response.json()["id"], response.json()["updatedAt"]

    response = await close(api, token, session_id, "skip")

    assert response.status_code == 204
    stored = (await api.get(f"{PATH}/{session_id}", headers=bearer(token))).json()
    assert (stored["status"], stored["outcome"]) == ("closed", "skip")
    assert stored["updatedAt"] >= updated_at
    assert (await close(api, token, session_id, "buy")).status_code == 204
    stored_again = (await api.get(f"{PATH}/{session_id}", headers=bearer(token))).json()
    assert stored_again == stored
    response = await send(api, token, session_id, "Wait, one more thing.")
    assert problems(response) == [("path.session_id", "session_closed")]
    assert len(model.calls) == 1
    for body, code in [({}, "missing"), ({"outcome": "maybe"}, "literal_error")]:
        response = await api.post(f"{PATH}/{session_id}/close", json=body, headers=bearer(token))
        assert [problem_code for _, problem_code in problems(response)] == [code], body
    assert await session_rows(db_connection) == [("closed", 1)]


async def test_a_bad_message_is_rejected_before_any_model_call(
    api: httpx.AsyncClient, use_model: Callable[[BaseChatModel], None]
) -> None:
    token = await create_account(api)
    use_model(scripted(turn()))
    response = await start(api, token)
    assert response.status_code == 201, response.text
    session_id = response.json()["id"]
    model = scripted(turn())
    use_model(model)

    for body, code in [
        ({}, "missing"),
        ({"text": "  "}, "blank"),
        ({"text": "x" * 4001}, "string_too_long"),
        ({"text": "Hi", "extra": 1}, "extra_forbidden"),
    ]:
        response = await api.post(f"{PATH}/{session_id}/messages", json=body, headers=bearer(token))
        assert [problem_code for _, problem_code in problems(response)][-1:] == [code], body
    assert model.calls == []


async def test_another_account_sees_none_of_the_sessions(
    api: httpx.AsyncClient, use_model: Callable[[BaseChatModel], None]
) -> None:
    token, other_token = await create_account(api), await create_account(api)
    use_model(scripted(turn()))
    response = await start(api, token)
    assert response.status_code == 201, response.text
    session_id = response.json()["id"]

    for method, path, body in [
        ("GET", f"{PATH}/{session_id}", None),
        ("POST", f"{PATH}/{session_id}/messages", {"text": "Hi"}),
        ("POST", f"{PATH}/{session_id}/close", {"outcome": "skip"}),
    ]:
        response = await api.request(method, path, json=body, headers=bearer(other_token))
        assert response.status_code == 404, path
        assert response.json()["error"]["message"] == "No session has this ID."
    assert (await api.get(f"{PATH}/{uuid.uuid4()}", headers=bearer(token))).status_code == 404
    stored = (await api.get(f"{PATH}/{session_id}", headers=bearer(token))).json()
    assert stored["status"] == "open"


def endless_tool_calls() -> ScriptedChatModel:
    # A new message each time: the agent runs a tool call with a given ID only once.
    return ScriptedChatModel(
        messages=(
            tool_calls(("list_catalog", {"categories": ["clothing"]})) for _ in itertools.count()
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
    "connection": (lambda: scripted(httpx.ConnectError("refused")), 502, "provider_error", 0),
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
    use_model(build_model())

    response = await start(api, token)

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
        == [("before_you_buy", CHAT_MODEL, 120, code)] * billed_count
    )
    assert await session_rows(db_connection) == []


async def test_a_failed_embedding_leaves_no_session_and_calls_no_model(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    model = scripted(turn())
    use_model(model)
    embeddings_route.mock(
        return_value=httpx.Response(502, json={"error": {"code": 502, "message": "Down"}})
    )

    response = await start(api, token)

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "provider_error"
    assert model.calls == []
    assert await session_rows(db_connection) == []


async def test_a_failed_later_turn_leaves_the_session_as_it_was(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    use_model(scripted(turn()))
    response = await start(api, token)
    assert response.status_code == 201, response.text
    session_id = response.json()["id"]
    use_model(scripted(tool_calls(("list_catalog", {})), httpx.ReadTimeout("slow")))

    response = await send(api, token, session_id, "Mine is worn out.")

    assert response.status_code == 504
    assert response.json()["error"]["code"] == "provider_timeout"
    assert response.json()["usage"] == BILLED
    assert await session_rows(db_connection) == [("open", 1)]
    assert await billed_calls(db_connection) == [
        ("before_you_buy", CHAT_MODEL, 120, None),
        ("before_you_buy", CHAT_MODEL, 120, "provider_timeout"),
    ]


def test_without_a_key_the_sessions_are_not_configured_and_call_nobody(
    make_settings: Callable[..., Settings],
) -> None:
    # The route fails before its first query, so this app needs no database.
    app = without_accounts(create_app(make_settings(openrouter_api_key=None)))

    with TestClient(app, base_url=LOCAL_URL) as client, respx.mock:
        response = client.post(PATH, json={"thing": THING}, headers=CLIENT_HEADERS)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "not_configured"


async def test_the_log_line_has_counts_but_no_text(
    api: httpx.AsyncClient,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)

    with caplog.at_level(logging.INFO):
        use_model(scripted(turn(item_ids=[SHELL])))
        response = await start(api, token, photo=photo_url(jpeg(40, 30)))
        assert response.status_code == 201, response.text
        session_id = response.json()["id"]
        use_model(
            scripted(
                tool_calls(("list_catalog", {"categories": ["clothing"]})),
                turn("Fair enough.", item_ids=[SHELL, "x" * 40], chunk_ids=["nope"]),
            )
        )
        response = await send(api, token, session_id, "Mine is worn out, honestly.")

    assert response.status_code == 200, response.text
    started = log_fields(caplog, PATH)
    assert {
        key: value for key, value in started.items() if key not in ("request_id", "latency_ms")
    } == {
        "method": "POST",
        "path": PATH,
        "status": 201,
        "with_photo": True,
        "similar_count": 3,
        "model": CHAT_MODEL,
        "turn_count": 0,
        "model_call_count": 1,
        "tool_call_count": 0,
        "reply_length": len("You own a shell jacket already."),
        "asked_question": True,
        "item_count": 1,
        "source_count": 0,
        "dropped_item_count": 0,
        "dropped_chunk_count": 0,
        "dropped_question": False,
    }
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
        "reply_length": len("Fair enough."),
        "asked_question": True,
        "item_count": 1,
        "source_count": 0,
        "dropped_item_count": 1,
        "dropped_chunk_count": 1,
        "dropped_question": False,
    }
    for text in ("Black rain jacket", "worn out", "Fair enough", "Navy shell jacket", "x" * 36):
        assert text not in caplog.text


async def test_the_turn_is_traced_under_the_request_id(
    app: FastAPI, api: httpx.AsyncClient, use_model: Callable[[BaseChatModel], None]
) -> None:
    token = await create_account(api)
    client = RecordingClient()
    assert app.state.tracing is None
    app.state.tracing = tracing_through(client)
    use_model(scripted(turn()))

    response = await start(api, token)

    assert response.status_code == 201, response.text
    (root,) = client.roots()
    assert root["id"] == uuid.UUID(response.headers["X-Request-ID"])
    assert (root["name"], root["session_name"]) == ("before_you_buy", "loot-explorer")
    assert root["inputs"]["messages"][0].content == OPENING


def test_grounding_keeps_the_items_and_the_chunks_the_agent_was_shown() -> None:
    shell, parka = uuid.uuid4(), uuid.uuid4()
    chunk_id = uuid.uuid4()
    trace = Trace()
    trace.add_item(shell, 1, "Shell")
    trace.add_item(parka, 2, "Parka")
    chunk_handle = trace.add_chunk(
        KnowledgeResult(chunk_id, "buying.md", "advice", "Buying", "Wait", "Text")
    )
    # The shell's digits with the parka's letter
    miscopied = handle(1)[:-1] + handle(2)[-1]
    model_turn = Turn(
        reply="R.",
        item_ids=[handle(2), handle(1), handle(2), handle(3), miscopied, str(shell)],
        # The chunk by its handle and by its ID, which the agent was never shown, and an invented one
        chunk_ids=[chunk_handle, str(chunk_id), "C2", "nope"],
        question="Q?",
    )

    grounded = ground(model_turn, trace)

    assert grounded.turn.model_dump(mode="json") == {
        "reply": "R.",
        "itemIds": [str(parka), str(shell)],
        "sources": [
            {
                "chunkId": str(chunk_id),
                "documentPath": "buying.md",
                "title": "Buying",
                "sectionPath": "Wait",
            }
        ],
        "question": "Q?",
    }
    assert grounded.dropped_item_ids == [handle(3), miscopied, str(shell)]
    assert grounded.dropped_chunk_ids == [str(chunk_id), "C2", "nope"]
    assert not grounded.dropped_question


@pytest.mark.parametrize(
    "reply",
    [
        "You own a shell already. What would this one do that it doesn't?",
        "You own a shell already; what would this one do that it doesn't? \n",
        "You own a shell. Would you call it “worn out”?",
        "You own a shell. (Is it worn out?)",
        "Куртка уже есть. Чем эта лучше?",
        "すでに一着あります。これは何が違いますか\uff1f",
        "لديك سترة. ما الذي تضيفه هذه؟",
    ],
)
def test_grounding_drops_the_question_of_a_reply_that_ends_in_one(reply: str) -> None:
    grounded = ground(Turn(reply=reply, question="What would this one do?"), Trace())

    assert grounded.turn.reply == reply
    assert grounded.turn.question is None
    assert grounded.dropped_question


async def test_two_turns_sent_at_once_are_both_stored(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    use_model(scripted(turn()))
    response = await start(api, token)
    assert response.status_code == 201, response.text
    session_id = response.json()["id"]
    asked: set[str] = set()

    def ready(messages: list[BaseMessage]) -> bool:
        # Each call answers once both turns have read the session and called the model.
        asked.add(messages[-1].text)
        return len(asked) == 2

    use_model(PacedChatModel(messages=iter([turn("First."), turn("Second.")]), ready=ready))
    responses: dict[str, httpx.Response] = {}

    async def say(text: str) -> None:
        responses[text] = await send(api, token, session_id, text)

    async with anyio.create_task_group() as group:
        group.start_soon(say, "Mine is worn out.")
        group.start_soon(say, "It is too heavy.")

    assert [response.status_code for response in responses.values()] == [200, 200]
    stored = (await api.get(f"{PATH}/{session_id}", headers=bearer(token))).json()
    assert sorted(message["text"] for message in stored["messages"][1:]) == [
        "It is too heavy.",
        "Mine is worn out.",
    ]
    assert await session_rows(db_connection) == [("open", 3)]


async def test_a_client_that_leaves_stops_the_turn_before_its_next_model_call(
    app: FastAPI,
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    use_model(scripted(turn()))
    response = await start(api, token)
    assert response.status_code == 201, response.text
    session_id = response.json()["id"]
    leave = anyio.Event()

    def ready(messages: list[BaseMessage]) -> bool:
        # The client leaves while the first call runs, which still answers.
        leave.set()
        return True

    model = PacedChatModel(
        messages=iter([tool_calls(("list_catalog", {})), turn("Never reached.")]), ready=ready
    )
    use_model(model)
    path = f"{PATH}/{session_id}/messages"

    with caplog.at_level(logging.INFO):
        await stream_over_asgi(
            app,
            path,
            {"text": "Mine is worn out."},
            {**CLIENT_HEADERS, **bearer(token)},
            [],
            leave,
            status=499,
        )

    assert len(model.calls) == 1
    # The opening turn's call, and the first call of this one, which ended
    assert [row for row in await billed_calls(db_connection) if row[0] == "before_you_buy"] == [
        ("before_you_buy", CHAT_MODEL, 120, None),
        ("before_you_buy", CHAT_MODEL, 120, None),
    ]
    assert await session_rows(db_connection) == [("open", 1)]
    fields = log_fields(caplog, path)
    assert {
        key: fields[key] for key in ("status", "cancelled", "model_call_count", "tool_call_count")
    } == {"status": 499, "cancelled": True, "model_call_count": 1, "tool_call_count": 1}


@pytest.mark.parametrize(
    "reply",
    [
        "You own a shell already.",
        "Is the shell worn out? Then replacing it is a good reason.",
        "You asked “why not?” and the shell is the answer.",
    ],
)
def test_grounding_keeps_the_question_of_a_reply_that_ends_in_a_statement(reply: str) -> None:
    grounded = ground(Turn(reply=reply, question="What would this one do?"), Trace())

    assert grounded.turn.question == "What would this one do?"
    assert not grounded.dropped_question


def test_grounding_drops_no_question_of_a_turn_without_one() -> None:
    grounded = ground(Turn(reply="What would this one do?"), Trace())

    assert grounded.turn.question is None
    assert not grounded.dropped_question
