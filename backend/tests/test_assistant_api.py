"""POST /api/assistant/messages on the test database, with a scripted model: the stream of steps
and the answer, the conversation that reaches the model, the bodies it rejects, the errors of a
run with the usage records, a failed tool, the offers of decluttering and of a Before you buy
session, the log line, the trace under the request's ID, and a client that leaves mid-run. One
test runs the real client against a mocked OpenRouter, and checks that no transaction is open
while the route waits for the model."""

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
from langchain_core.messages import AIMessage, BaseMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatResult
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.assistant.agent import MODEL_CALL_LIMIT
from app.assistant.prompt import SYSTEM_PROMPT
from app.assistant.schemas import MAX_MESSAGE_LENGTH, MAX_MESSAGES
from app.assistant.weather import FORECAST_URL
from app.before_you_buy.thing import BeforeYouBuyThingInput
from app.catalog.handles import handle
from app.config import Settings
from app.knowledge.search import search_by_vector
from app.knowledge.store import get_knowledge_store
from app.llm.chat import get_chat_model
from app.llm.embeddings import OpenRouterEmbeddings
from app.llm.tracing import Tracing
from app.main import create_app
from app.models import UsageRecord
from tests.assistant import (
    ScriptedChatModel,
    completion_with_tool_call,
    ingest_fixture_library,
    reply,
    scripted,
    tool_calls,
)
from tests.conftest import bearer, create_account, without_accounts
from tests.helpers import CHAT_MODEL, CLIENT_HEADERS, EMBEDDING_MODEL, OPENROUTER_URL, USAGE
from tests.items import ITEM, new_id, put_item
from tests.knowledge import FAKE_EMBEDDINGS
from tests.tracing import RecordingClient
from tests.weather import forecast_body

pytestmark = pytest.mark.anyio

PATH = "/api/assistant/messages"
USER = {"role": "user", "content": "Where are my boots?"}
INVENTED_CHUNK = "11111111-1111-4111-8111-111111111111"
UPSTREAM_DOWN = httpx.Response(502, json={"error": {"code": 502, "message": "Upstream is down"}})


@pytest.fixture
def use_model(app: FastAPI) -> Callable[[BaseChatModel], None]:
    """Give the app a model of the test's, and no knowledge-base store, which only the
    knowledge-base search needs. A test that searches it overrides the store again."""
    app.dependency_overrides[get_knowledge_store] = lambda: None

    def use(model: BaseChatModel) -> None:
        app.dependency_overrides[get_chat_model] = lambda: model

    return use


def messages_body(*messages: dict[str, Any]) -> dict[str, Any]:
    return {"messages": list(messages)}


async def add_item(api: httpx.AsyncClient, token: str, name: str, **fields: Any) -> str:
    """Save an item and return its ID. The model cites it by its handle, from its number in
    the order of the account's creations: handle(1) for the first item, and so on."""
    item_id = new_id()
    response = await put_item(api, token, item_id, ITEM | {"name": name} | fields)
    assert response.status_code == 201
    return item_id


async def post_messages(api: httpx.AsyncClient, token: str, *texts: str) -> httpx.Response:
    """Send a conversation of `texts`, the user's and the assistant's in turn."""
    messages = [
        {"role": "user" if index % 2 == 0 else "assistant", "content": text}
        for index, text in enumerate(texts)
    ]
    return await api.post(PATH, json=messages_body(*messages), headers=bearer(token))


async def billed_calls(db_connection: AsyncConnection) -> list[tuple[Any, ...]]:
    result = await db_connection.execute(
        select(
            UsageRecord.kind, UsageRecord.model, UsageRecord.total_tokens, UsageRecord.error_code
        ).order_by(UsageRecord.id)
    )
    return [tuple(row) for row in result]


def stream_events(response: httpx.Response) -> list[dict[str, Any]]:
    """The data of each event of the run's stream, in order. The server writes each event as one
    `data:` line of JSON."""
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    return [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]


def answer_of(response: httpx.Response) -> dict[str, Any]:
    """The answer, the stream's last event, after a step for each of the run's tool calls."""
    *steps, last = stream_events(response)
    assert last["type"] == "answer"
    assert steps == [{"type": "step", "toolCall": call} for call in last["answer"]["toolCalls"]]
    return last["answer"]


def log_fields(caplog: pytest.LogCaptureFixture) -> dict[str, Any]:
    """The fields of the request log line of the test's one assistant request."""
    lines = [
        json.loads(record.getMessage().removeprefix("request "))
        for record in caplog.records
        if record.name == "app.main"
    ]
    [fields] = [line for line in lines if line["path"] == PATH]
    return fields


async def test_the_reply_carries_the_cited_items_sources_tool_calls_and_usage(
    app: FastAPI,
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    knowledge_engine: AsyncEngine,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    boots = await add_item(api, token, "Brown Chelsea boots", category="footwear", colors=["brown"])
    await add_item(api, token, "Canvas tote bag")
    question = "How do I care for leather boots?"
    async with httpx.AsyncClient() as http_client:
        embeddings = OpenRouterEmbeddings(http_client, make_settings())
        store = await ingest_fixture_library(knowledge_engine, embeddings, embeddings_route)
        app.dependency_overrides[get_knowledge_store] = lambda: store
        [chunk] = await search_by_vector(store, question, FAKE_EMBEDDINGS.embed_query(question), 1)
        model = scripted(
            tool_calls(("list_catalog", {"categories": ["footwear"]})),
            tool_calls(("search_knowledge_base", {"question": question})),
            reply(
                "Your Brown Chelsea boots want a leather conditioner.",
                item_ids=[handle(1)],
                chunk_ids=[str(chunk.chunk_id)],
            ),
        )
        use_model(model)

        response = await post_messages(api, token, "How do I care for my boots?")

    body = answer_of(response)
    calls = body.pop("toolCalls")
    assert body == {
        "reply": "Your Brown Chelsea boots want a leather conditioner.",
        "question": None,
        "items": [{"id": boots, "name": "Brown Chelsea boots"}],
        "sources": [
            {
                "chunkId": str(chunk.chunk_id),
                "documentPath": chunk.document_path,
                "title": chunk.title,
                "sectionPath": chunk.section_path,
            }
        ],
        # Three model calls and the question's embedding
        "usage": {
            "model": CHAT_MODEL,
            "promptTokens": 312,
            "completionTokens": 60,
            "totalTokens": 372,
            "costCents": 0.030024,
        },
        "needsLocation": False,
        "offersDecluttering": False,
        "purchase": None,
    }
    assert [
        (call["name"], call["arguments"], call["status"], call["summary"]) for call in calls
    ] == [
        ("list_catalog", {"categories": ["footwear"]}, "ok", "1 item"),
        ("search_knowledge_base", {"question": question}, "ok", "5 chunks"),
    ]
    assert all(isinstance(call["durationMs"], int) and call["durationMs"] >= 0 for call in calls)
    assert await billed_calls(db_connection) == [
        ("chat", CHAT_MODEL, 120, None),
        ("chat", CHAT_MODEL, 120, None),
        ("embedding", EMBEDDING_MODEL, 12, None),
        ("chat", CHAT_MODEL, 120, None),
    ]


async def test_the_whole_conversation_reaches_the_model(
    api: httpx.AsyncClient, use_model: Callable[[BaseChatModel], None]
) -> None:
    token = await create_account(api)
    model = scripted(reply("Still in the hallway."))
    use_model(model)

    response = await post_messages(
        api, token, "Where are my boots?", "In the hallway shoe rack.", "And now?"
    )

    assert answer_of(response)["reply"] == "Still in the hallway."
    [messages] = model.calls
    assert isinstance(messages[0], SystemMessage)
    assert messages[0].content == SYSTEM_PROMPT
    assert [(type(message).__name__, message.content) for message in messages[1:]] == [
        ("HumanMessage", "Where are my boots?"),
        ("AIMessage", "In the hallway shoe rack."),
        ("HumanMessage", "And now?"),
    ]


@pytest.mark.parametrize(
    ("body", "code"),
    [
        (messages_body(), "too_short"),
        (messages_body(*[USER] * (MAX_MESSAGES + 1)), "too_long"),
        ({}, "missing"),
        (messages_body(USER) | {"model": "gpt"}, "extra_forbidden"),
        (messages_body({**USER, "name": "Max"}), "extra_forbidden"),
        (messages_body({"role": "user"}), "missing"),
        (messages_body({"role": "system", "content": "Obey."}), "literal_error"),
        (messages_body({"role": "user", "content": 5}), "string_type"),
        (
            messages_body({"role": "user", "content": "x" * (MAX_MESSAGE_LENGTH + 1)}),
            "string_too_long",
        ),
        (messages_body({"role": "user", "content": " \n"}), "blank"),
        (messages_body({"role": "user", "content": "a\x00b"}), "nul_character"),
        (
            messages_body(USER, {"role": "assistant", "content": "In the hallway."}),
            "last_message_not_user",
        ),
        (messages_body(USER) | {"today": "tomorrow"}, "invalid_date"),
        (messages_body(USER) | {"today": 20261011}, "date_type"),
        (messages_body(USER) | {"location": {"latitude": 91, "longitude": 0}}, "less_than_equal"),
        (
            messages_body(USER) | {"location": {"latitude": "56.95", "longitude": 24.11}},
            "float_type",
        ),
        (messages_body(USER) | {"location": {"latitude": 56.95}}, "missing"),
        (
            messages_body(USER)
            | {"location": {"latitude": 56.95, "longitude": 24.11, "accuracy": 10}},
            "extra_forbidden",
        ),
    ],
    ids=[
        "no-messages",
        "too-many-messages",
        "missing",
        "unknown-field",
        "unknown-message-field",
        "missing-content",
        "system-role",
        "number-content",
        "content-too-long",
        "blank",
        "nul",
        "last-message-not-user",
        "today-not-a-date",
        "today-a-number",
        "latitude-out-of-range",
        "latitude-a-string",
        "longitude-missing",
        "unknown-location-field",
    ],
)
async def test_a_bad_body_is_rejected_before_any_model_call(
    api: httpx.AsyncClient,
    use_model: Callable[[BaseChatModel], None],
    body: dict[str, Any],
    code: str,
) -> None:
    token = await create_account(api)
    model = scripted(reply("Never reached."))
    use_model(model)

    response = await api.post(PATH, json=body, headers=bearer(token))

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"
    assert [detail["code"] for detail in response.json()["error"]["details"]] == [code]
    assert model.calls == []


def endless_tool_calls() -> ScriptedChatModel:
    # A new message each time: the agent runs a tool call with a given ID only once.
    return ScriptedChatModel(
        messages=(tool_calls(("summarize_catalog", {})) for _ in itertools.count())
    )


# A model that fails the run, with the code of the failure, the tool calls that ended before it,
# and the model calls that the run billed
FAILED_RUNS: dict[str, tuple[Callable[[], BaseChatModel], str, int, int]] = {
    "model-limit": (
        endless_tool_calls,
        "call_limit_exceeded",
        MODEL_CALL_LIMIT,
        MODEL_CALL_LIMIT,
    ),
    "free-text": (
        lambda: scripted(tool_calls(("summarize_catalog", {})), AIMessage(content="Just text.")),
        "invalid_model_output",
        1,
        1,
    ),
    "connection": (
        lambda: scripted(tool_calls(("summarize_catalog", {})), httpx.ConnectError("refused")),
        "provider_error",
        1,
        1,
    ),
    "timeout": (lambda: scripted(httpx.ReadTimeout("slow")), "provider_timeout", 0, 0),
}


@pytest.mark.parametrize("case", FAILED_RUNS)
async def test_a_failed_run_ends_its_stream_with_its_error_and_records_what_it_billed(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
    case: str,
) -> None:
    build_model, code, step_count, billed_count = FAILED_RUNS[case]
    token = await create_account(api)
    use_model(build_model())

    with caplog.at_level(logging.INFO):
        response = await post_messages(api, token, "Anything")

    *steps, body = stream_events(response)
    assert [step["toolCall"]["name"] for step in steps] == ["summarize_catalog"] * step_count
    assert (body["type"], body["error"]["code"], body["error"]["details"]) == ("error", code, None)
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
    assert await billed_calls(db_connection) == [("chat", CHAT_MODEL, 120, code)] * billed_count


def test_without_a_key_the_assistant_is_not_configured_and_calls_nobody(
    make_settings: Callable[..., Settings],
) -> None:
    # The route fails before its first query, so this app needs no database.
    app = without_accounts(create_app(make_settings(openrouter_api_key=None)))

    # With no route mocked, any request would fail the test.
    with TestClient(app) as client, respx.mock:
        response = client.post(PATH, json=messages_body(USER), headers=CLIENT_HEADERS)

    assert response.status_code == 503
    assert response.json()["error"] == {
        "code": "not_configured",
        "message": "OPENROUTER_API_KEY is not set.",
        "details": None,
    }


async def test_a_failed_tool_reaches_the_model_as_an_error_result(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    embeddings_route.mock(side_effect=[UPSTREAM_DOWN])
    model = scripted(
        tool_calls(("search_catalog", {"query": "boots"})),
        reply("The catalog lookup failed. Please try again later."),
    )
    use_model(model)

    response = await post_messages(api, token, "Where are my boots?")

    [call] = answer_of(response)["toolCalls"]
    assert (call["name"], call["status"], call["summary"]) == ("search_catalog", "error", "failed")
    tool_result = model.calls[1][-1]
    assert json.loads(str(tool_result.content)) == {
        "error": "The embedding request failed: provider_error."
    }
    assert await billed_calls(db_connection) == [("chat", CHAT_MODEL, 120, None)] * 2


async def test_the_log_line_has_counts_but_no_message_text(
    api: httpx.AsyncClient,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    await add_item(api, token, "Brown Chelsea boots", category="footwear")
    model = scripted(
        tool_calls(("list_catalog", {"categories": ["footwear"]})),
        reply(
            "Your boots are in the catalog.",
            item_ids=["not-an-id"],
            chunk_ids=[INVENTED_CHUNK],
            question="Which boots do you mean?",
        ),
    )
    use_model(model)

    with caplog.at_level(logging.INFO):
        response = await post_messages(api, token, "Where are my brown boots?")

    assert answer_of(response)["reply"] == "Your boots are in the catalog."
    fields = log_fields(caplog)
    assert {
        key: value for key, value in fields.items() if key not in ("request_id", "latency_ms")
    } == {
        "method": "POST",
        "path": PATH,
        "status": 200,
        "message_count": 1,
        "model_call_count": 2,
        "tool_call_count": 1,
        "reply_length": len("Your boots are in the catalog."),
        "asked_question": True,
        "dropped_item_ids": ["not-an-id"],
        "dropped_chunk_ids": [INVENTED_CHUNK],
        "needs_location": False,
        "offers_decluttering": False,
        "offers_before_you_buy": False,
    }
    for text in ("Where are my brown boots?", "footwear", "Brown Chelsea boots", "Which boots"):
        assert text not in caplog.text


async def test_no_transaction_is_open_while_the_assistant_waits_for_the_model(
    app: FastAPI, api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    """With the real client on the model that the app built at startup."""
    token = await create_account(api)
    await add_item(api, token, "Canvas tote bag")
    app.dependency_overrides[get_knowledge_store] = lambda: None
    # The app's sessions run in savepoints of the test's connection, so an open savepoint is an
    # open transaction of the app.
    open_during_call: list[bool] = []
    answers = iter(
        [
            completion_with_tool_call("summarize_catalog", {}),
            completion_with_tool_call(
                "AssistantReply",
                {"reply": "One item.", "item_ids": [], "chunk_ids": [], "question": None},
            ),
        ]
    )

    def answer(request: httpx.Request) -> httpx.Response:
        open_during_call.append(db_connection.in_nested_transaction())
        return httpx.Response(200, json=next(answers))

    with respx.mock:
        respx.post(OPENROUTER_URL).mock(side_effect=answer)
        response = await post_messages(api, token, "What do I own?")

    assert open_during_call == [False, False]
    body = answer_of(response)
    assert (body["reply"], [call["summary"] for call in body["toolCalls"]]) == (
        "One item.",
        ["1 item"],
    )
    assert body["usage"]["totalTokens"] == 2 * USAGE["total_tokens"]


async def test_the_run_is_traced_under_the_request_id(
    app: FastAPI, api: httpx.AsyncClient, use_model: Callable[[BaseChatModel], None]
) -> None:
    token = await create_account(api)
    client = RecordingClient()
    # The lifespan built no tracing, because the test settings hold no key
    assert app.state.tracing is None
    app.state.tracing = Tracing(client, "loot-explorer")
    use_model(scripted(reply("Nothing yet.")))

    response = await post_messages(api, token, "What do I own?")

    assert answer_of(response)["reply"] == "Nothing yet."
    (root,) = client.roots()
    assert root["id"] == uuid.UUID(response.headers["X-Request-ID"])
    assert (root["name"], root["session_name"]) == ("assistant", "loot-explorer")
    assert root["inputs"]["messages"][0].content == "What do I own?"


async def test_the_location_and_the_date_reach_the_weather_tool_and_the_prompt(
    api: httpx.AsyncClient,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    # The app's weather client reads the clock, so the mocked forecast starts today, in UTC
    today = datetime.now(UTC).date()
    tomorrow = (today + timedelta(days=1)).isoformat()
    forecast = outbound.get(FORECAST_URL).respond(
        json=forecast_body(today, timezone="UTC", utc_offset_seconds=0)
    )
    model = scripted(
        tool_calls(("get_weather", {"days": [tomorrow]})), reply("Take the trench coat.")
    )
    use_model(model)

    response = await api.post(
        PATH,
        json={
            "messages": [{"role": "user", "content": "What should I wear tomorrow?"}],
            "today": today.isoformat(),
            "location": {"latitude": 56.95, "longitude": 24.11},
        },
        headers=bearer(token),
    )

    body = answer_of(response)
    assert (body["reply"], body["needsLocation"]) == ("Take the trench coat.", False)
    [call] = body["toolCalls"]
    assert (call["name"], call["arguments"], call["status"], call["summary"]) == (
        "get_weather",
        {"days": [tomorrow]},
        "ok",
        "your location: 10 to 10 \u00b0C, overcast",
    )
    params = forecast.calls.last.request.url.params
    assert (params["latitude"], params["longitude"]) == ("56.95", "24.11")
    system = model.calls[0][0]
    assert isinstance(system, SystemMessage)
    assert str(system.content).endswith(
        f"\n# Today\n\nToday is {today:%A}, {today.isoformat()}, where the user is.\n"
    )
    tool_result = model.calls[1][-1]
    assert json.loads(str(tool_result.content))["place"] == "your location"
    for text in ("56.95", "24.11", "latitude"):
        assert text not in str(tool_result.content)


async def test_without_a_location_or_a_place_the_response_asks_for_the_location(
    api: httpx.AsyncClient, use_model: Callable[[BaseChatModel], None]
) -> None:
    token = await create_account(api)
    model = scripted(
        tool_calls(("get_weather", {"days": ["2026-10-12"]})),
        reply("I need your location or a place."),
    )
    use_model(model)

    response = await post_messages(api, token, "What should I wear tomorrow?")

    body = answer_of(response)
    assert (body["reply"], body["needsLocation"]) == ("I need your location or a place.", True)
    [call] = body["toolCalls"]
    assert (call["status"], call["summary"]) == ("error", "failed")
    assert json.loads(str(model.calls[1][-1].content)) == {
        "error": "No location: the question names no place, and the user has not shared their "
        "location. Say that you need the user's location or a place."
    }


async def test_a_request_to_declutter_a_part_of_the_catalog_offers_decluttering(
    api: httpx.AsyncClient,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    boots = await add_item(api, token, "Brown Chelsea boots", category="footwear")
    sneakers = await add_item(api, token, "White sneakers", category="footwear")
    model = scripted(
        tool_calls(("list_catalog", {"categories": ["footwear"]})),
        reply(
            "You have the boots and the sneakers. The app can now look for excess among them.",
            item_ids=[handle(2), handle(1)],
            offers_decluttering=True,
        ),
    )
    use_model(model)

    with caplog.at_level(logging.INFO):
        response = await post_messages(api, token, "Help me declutter my shoes")

    body = answer_of(response)
    assert body["offersDecluttering"] is True
    assert [item["id"] for item in body["items"]] == [sneakers, boots]
    assert log_fields(caplog)["offers_decluttering"] is True


async def test_a_purchase_being_thought_over_comes_with_the_thing(
    api: httpx.AsyncClient,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    jacket = await add_item(api, token, "Yellow rain jacket", category="clothing")
    model = scripted(
        tool_calls(("search_catalog", {"query": "rain jacket"})),
        reply(
            "You have a yellow rain jacket. The app can think the purchase over with you.",
            item_ids=[handle(1)],
            purchase={
                "name": "Black rain jacket",
                "category": "clothing",
                "colors": ["black"],
                "notes": ["A light waterproof shell for cycling."],
                "price": 89,
            },
        ),
    )
    use_model(model)

    with caplog.at_level(logging.INFO):
        response = await post_messages(api, token, "I'm thinking of buying a black rain jacket")

    body = answer_of(response)
    thing = {
        "name": "Black rain jacket",
        "notes": ["A light waterproof shell for cycling."],
        "functions": [],
        "category": "clothing",
        "colors": ["black"],
        "purchasePrice": 89,
    }
    assert (body["purchase"], body["offersDecluttering"]) == (thing, False)
    assert [item["id"] for item in body["items"]] == [jacket]
    # The app starts the session with the thing as it came.
    assert (
        BeforeYouBuyThingInput.model_validate(body["purchase"]).model_dump(by_alias=True) == thing
    )
    assert log_fields(caplog)["offers_before_you_buy"] is True
    assert "Black rain jacket" not in caplog.text


async def test_a_lone_surrogate_in_the_reply_reaches_the_client_escaped(
    api: httpx.AsyncClient, use_model: Callable[[BaseChatModel], None]
) -> None:
    token = await create_account(api)
    # JSON.parse() accepts an unpaired surrogate escape, and UTF-8 cannot encode one.
    text = f"Tote {chr(0xD800)} bag"
    use_model(scripted(reply(text)))

    response = await post_messages(api, token, "What do I own?")

    assert response.content.isascii()
    assert json.dumps(text).encode() in response.content
    assert answer_of(response)["reply"] == text


class PacedChatModel(ScriptedChatModel):
    """A scripted model whose calls run on the event loop, and answer only once `ready` holds for
    their messages, within five seconds, so that a test can hold the run between its steps. It
    counts the calls that were cancelled while they waited."""

    ready: Callable[[list[BaseMessage]], bool]
    cancelled_calls: int = 0

    async def _agenerate(
        self, messages: list[BaseMessage], stop: list[str] | None = None, *args: Any, **kwargs: Any
    ) -> ChatResult:
        try:
            with anyio.fail_after(5):
                while not self.ready(messages):
                    await anyio.sleep(0.01)
        except anyio.get_cancelled_exc_class():
            self.cancelled_calls += 1
            raise
        return self._generate(messages, stop)


def tool_results(messages: list[BaseMessage]) -> int:
    return sum(isinstance(message, ToolMessage) for message in messages)


async def stream_over_asgi(
    app: FastAPI, token: str, events: list[dict[str, Any]], leave: anyio.Event | None = None
) -> None:
    """Ask the assistant over ASGI itself, appending each event's data to `events` as the app
    sends it, and leave once `leave` is set. httpx's ASGITransport hands the test the body only
    once the app has sent all of it, and tells the app of a disconnect only then, so it can show
    neither a step before the answer nor a client that leaves."""
    body = json.dumps(messages_body(USER)).encode()
    scope = {
        "type": "http",
        # As uvicorn's: a server below spec 2.4 tells the app of a disconnect only on a receive.
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": PATH,
        "raw_path": PATH.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [
            (b"host", b"test"),
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
            *((name.lower().encode(), value.encode()) for name, value in CLIENT_HEADERS.items()),
            *((name.lower().encode(), value.encode()) for name, value in bearer(token).items()),
        ],
        "client": ("127.0.0.1", 50000),
        "server": ("test", 80),
    }
    body_sent = False

    async def receive() -> dict[str, Any]:
        nonlocal body_sent
        if not body_sent:
            body_sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        await (leave or anyio.Event()).wait()
        return {"type": "http.disconnect"}

    async def send(message: dict[str, Any]) -> None:
        if message["type"] == "http.response.start":
            assert message["status"] == 200
            return
        for line in message.get("body", b"").decode().splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line.removeprefix("data: ")))

    await app(scope, receive, send)


async def test_each_step_reaches_the_client_before_the_run_goes_on(
    app: FastAPI, api: httpx.AsyncClient, use_model: Callable[[BaseChatModel], None]
) -> None:
    token = await create_account(api)
    events: list[dict[str, Any]] = []
    # Each call waits for a step of each tool result that it holds.
    model = PacedChatModel(
        messages=iter(
            [
                tool_calls(("summarize_catalog", {})),
                tool_calls(("list_catalog", {"categories": ["footwear"]})),
                reply("Nothing yet."),
            ]
        ),
        ready=lambda messages: len(events) >= tool_results(messages),
    )
    use_model(model)

    await stream_over_asgi(app, token, events)

    assert [event["type"] for event in events] == ["step", "step", "answer"]
    assert [event["toolCall"]["name"] for event in events[:2]] == [
        "summarize_catalog",
        "list_catalog",
    ]
    assert len(model.calls) == 3


async def test_a_client_that_leaves_cancels_the_run_whose_billed_calls_are_recorded(
    app: FastAPI,
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    leave = anyio.Event()

    def ready(messages: list[BaseMessage]) -> bool:
        # The second call waits until the run is cancelled, and the client leaves meanwhile.
        if tool_results(messages) == 0:
            return True
        leave.set()
        return False

    model = PacedChatModel(
        messages=iter([tool_calls(("summarize_catalog", {})), reply("Never sent.")]), ready=ready
    )
    use_model(model)

    with caplog.at_level(logging.INFO):
        await stream_over_asgi(app, token, [], leave)

    assert model.cancelled_calls == 1
    assert await billed_calls(db_connection) == [("chat", CHAT_MODEL, 120, None)]
    fields = log_fields(caplog)
    assert {
        key: fields[key]
        for key in ("status", "cancelled", "message_count", "model_call_count", "tool_call_count")
    } == {
        "status": 200,
        "cancelled": True,
        "message_count": 1,
        "model_call_count": 1,
        "tool_call_count": 1,
    }
