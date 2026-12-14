"""The assistant's routes on the test database, with a scripted model: the stream of steps and
the answer, the conversation that the server keeps, replays, trims and clears, a message sent
again, each account's own, the bodies it rejects, the errors of a run with the usage records, a
failed tool, the offer of a Before you buy session, the log line, the trace under the request's
ID, and a client that leaves mid-run. One test runs the real client against a mocked OpenRouter,
and checks that no transaction is open while the route waits for the model.
tests/test_assistant_replaceable.py has the search for replaceable things."""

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
from langchain_core.callbacks import AsyncCallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatResult
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.assistant.agent import MODEL_CALL_LIMIT
from app.assistant.history import KEPT_EXCHANGES, MAX_EXCHANGES, fold_into_summary
from app.assistant.prompt import SYSTEM_PROMPT, PersonNote, system_prompt
from app.assistant.router import MessageKey, RunningMessages, get_running_messages
from app.assistant.schemas import MAX_MESSAGE_LENGTH
from app.assistant.summary import SUMMARY_PROMPT
from app.assistant.weather import FORECAST_URL
from app.auth.tokens import hash_token
from app.before_you_buy.thing import BeforeYouBuyThingInput
from app.catalog.handles import handle
from app.config import Settings
from app.knowledge.search import search_by_vector
from app.knowledge.store import get_knowledge_store
from app.llm.chat import get_chat_model
from app.llm.embeddings import OpenRouterEmbeddings
from app.main import create_app
from app.models import Account, SignIn, UsageRecord
from app.request_limit import within_request_limit
from tests.assistant import (
    PacedChatModel,
    ScriptedChatModel,
    as_chat_model,
    completion_with_tool_call,
    ingest_fixture_library,
    reply,
    scripted,
    tool_calls,
)
from tests.conftest import bearer, create_account, db_session, without_accounts
from tests.helpers import (
    CHAT_MODEL,
    CLIENT_HEADERS,
    EMBEDDING_MODEL,
    LOCAL_URL,
    OPENROUTER_URL,
    USAGE,
    completion,
    stream_over_asgi,
)
from tests.items import ITEM, new_id, note, put_item
from tests.knowledge import FAKE_EMBEDDINGS
from tests.tracing import RecordingClient, tracing_through
from tests.vectors import account_of
from tests.weather import forecast_body

pytestmark = pytest.mark.anyio

PATH = "/api/assistant/messages"
QUESTION = "Where are my boots?"
INVENTED_CHUNK = "C9"
UPSTREAM_DOWN = httpx.Response(502, json={"error": {"code": 502, "message": "Upstream is down"}})


@pytest.fixture
def use_model(app: FastAPI) -> Callable[[BaseChatModel], None]:
    """Give the app a model of the test's, and no knowledge-base store, which only the
    knowledge-base search needs. A test that searches it overrides the store again."""
    app.dependency_overrides[get_knowledge_store] = lambda: None

    def use(model: BaseChatModel) -> None:
        app.dependency_overrides[get_chat_model] = lambda: as_chat_model(model)

    return use


@pytest.fixture
def without_request_limit(app: FastAPI) -> None:
    """The app without the limit of the requests that call a model, for a test that sends more
    messages than it lets through in a minute."""

    async def no_limit() -> None:
        return None

    app.dependency_overrides[within_request_limit] = no_limit


def message_body(text: str = QUESTION, **fields: Any) -> dict[str, Any]:
    """A request body: the message, with a new ID, and `fields` beside it."""
    return {"id": new_id(), "text": text, **fields}


async def add_item(api: httpx.AsyncClient, token: str, name: str, **fields: Any) -> str:
    """Save an item and return its ID. The model cites it by its handle, from its number in
    the order of the account's creations: handle(1) for the first item, and so on."""
    item_id = new_id()
    response = await put_item(api, token, item_id, ITEM | {"name": name} | fields)
    assert response.status_code == 201
    return item_id


async def post_message(
    api: httpx.AsyncClient, token: str, text: str = QUESTION, **fields: Any
) -> httpx.Response:
    """Send one message of the conversation, with a new ID."""
    return await api.post(PATH, json=message_body(text, **fields), headers=bearer(token))


async def read_conversation(api: httpx.AsyncClient, token: str) -> list[dict[str, Any]]:
    """The stored exchanges, as `GET` returns them."""
    response = await api.get(PATH, headers=bearer(token))
    assert response.status_code == 200
    return response.json()["messages"]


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
    """The fields of the request log line of the test's one message to the assistant."""
    lines = [
        json.loads(record.getMessage().removeprefix("request "))
        for record in caplog.records
        if record.name == "app.main"
    ]
    [fields] = [line for line in lines if (line["method"], line["path"]) == ("POST", PATH)]
    return fields


async def test_the_reply_carries_the_cited_items_sources_tool_calls_and_usage(
    app: FastAPI,
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    db_engine: AsyncEngine,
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
        store = await ingest_fixture_library(db_engine, embeddings, embeddings_route)
        app.dependency_overrides[get_knowledge_store] = lambda: store
        [chunk] = await search_by_vector(store, question, FAKE_EMBEDDINGS.embed_query(question), 1)
        model = scripted(
            tool_calls(("list_catalog", {"categories": ["footwear"]})),
            tool_calls(("search_knowledge_base", {"question": question})),
            reply(
                "Your Brown Chelsea boots want a leather conditioner.",
                item_ids=[handle(1)],
                # The search's first chunk, the one found above
                chunk_ids=["C1"],
            ),
        )
        use_model(model)

        response = await post_message(api, token, "How do I care for my boots?")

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
        "weather": [],
        "replaceable": None,
        "purchase": None,
        "openItemId": None,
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


async def test_the_stored_conversation_reaches_the_model_and_the_chat(
    api: httpx.AsyncClient, use_model: Callable[[BaseChatModel], None]
) -> None:
    token = await create_account(api)
    model = scripted(
        reply("In the hallway shoe rack.", question="The brown ones?"), reply("Still there.")
    )
    use_model(model)
    first, second = message_body("Where are my boots?"), message_body("And now?")

    first_answer = answer_of(await api.post(PATH, json=first, headers=bearer(token)))
    second_answer = answer_of(await api.post(PATH, json=second, headers=bearer(token)))

    assert second_answer["reply"] == "Still there."
    _, messages = model.calls
    assert isinstance(messages[0], SystemMessage)
    assert messages[0].content == SYSTEM_PROMPT
    # The answer as the chat shows it, with the clarifying question under the reply
    assert [(type(message).__name__, message.content) for message in messages[1:]] == [
        ("HumanMessage", "Where are my boots?"),
        ("AIMessage", "In the hallway shoe rack.\n\nThe brown ones?"),
        ("HumanMessage", "And now?"),
    ]
    assert await read_conversation(api, token) == [
        {"id": first["id"], "text": "Where are my boots?", "answer": first_answer},
        {"id": second["id"], "text": "And now?", "answer": second_answer},
    ]


async def test_the_stream_goes_uncompressed_to_a_client_that_accepts_gzip(
    api: httpx.AsyncClient, use_model: Callable[[BaseChatModel], None]
) -> None:
    token = await create_account(api)
    long_reply = "In the hallway shoe rack, beside the umbrellas. " * 20
    use_model(scripted(reply(long_reply)))

    response = await api.post(
        PATH, json=message_body(), headers=bearer(token) | {"Accept-Encoding": "gzip"}
    )

    assert "Content-Encoding" not in response.headers
    assert len(response.content) >= 500
    assert answer_of(response)["reply"] == long_reply


async def test_a_conversation_past_its_window_is_folded_into_the_summary_after_the_answer(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
    without_request_limit: None,
) -> None:
    token = await create_account(api)
    count = MAX_EXCHANGES + 1
    folded = count - KEPT_EXCHANGES
    model = scripted(*(reply(f"Answer {number}") for number in range(1, count + 2)))
    use_model(model)
    summary = "The person sent numbered messages."
    summary_route = outbound.post(OPENROUTER_URL).respond(json=completion(summary))
    for number in range(1, count):
        response = await post_message(api, token, f"Message {number}")
        assert answer_of(response)["reply"] == f"Answer {number}"
    assert not summary_route.called
    caplog.clear()

    with caplog.at_level(logging.INFO):
        response = await post_message(api, token, f"Message {count}")

    assert answer_of(response)["reply"] == f"Answer {count}"
    # The run replayed every exchange before it, and the fold came after the answer.
    *history, _ = model.calls[-1][1:]
    assert len(history) == 2 * (count - 1)
    [call] = summary_route.calls
    body = json.loads(call.request.content)
    assert (body["model"], body["reasoning"]) == (CHAT_MODEL, {"effort": "low"})
    assert body["messages"] == [
        {"role": "system", "content": SUMMARY_PROMPT},
        {
            "role": "user",
            "content": "# The summary so far\n\nNone yet.\n\n"
            "# The exchanges that leave the conversation, oldest first\n\n"
            + "\n\n".join(
                f"Person: Message {number}\nAssistant: Answer {number}"
                for number in range(1, folded + 1)
            ),
        },
    ]
    assert [message["text"] for message in await read_conversation(api, token)] == [
        f"Message {number}" for number in range(folded + 1, count + 1)
    ]
    fields = log_fields(caplog)
    assert (fields["folded_exchange_count"], fields["summary_length"]) == (folded, len(summary))
    assert ("summary", CHAT_MODEL, 2270, None) in await billed_calls(db_connection)

    await post_message(api, token, "One more")

    system, *history, last = model.calls[-1]
    assert system.content == system_prompt(CHAT_MODEL, None, (), summary)
    assert [message.content for message in history] == [
        text
        for number in range(folded + 1, count + 1)
        for text in (f"Message {number}", f"Answer {number}")
    ]
    assert last.content == "One more"
    # Within the window again: no second fold
    assert summary_route.call_count == 1


async def test_a_failed_fold_leaves_the_exchanges_to_the_next_one(
    api: httpx.AsyncClient,
    outbound: respx.MockRouter,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
    without_request_limit: None,
) -> None:
    token = await create_account(api)
    count = MAX_EXCHANGES + 1
    model = scripted(*(reply(f"Answer {number}") for number in range(1, count + 2)))
    use_model(model)
    summary_route = outbound.post(OPENROUTER_URL).mock(
        side_effect=[UPSTREAM_DOWN, httpx.Response(200, json=completion("Numbered messages."))]
    )
    for number in range(1, count):
        await post_message(api, token, f"Message {number}")
    caplog.clear()

    with caplog.at_level(logging.INFO):
        response = await post_message(api, token, f"Message {count}")

    assert answer_of(response)["reply"] == f"Answer {count}"
    assert log_fields(caplog)["summary_error"] == "provider_error"
    assert len(await read_conversation(api, token)) == count

    await post_message(api, token, "One more")

    # The next run replayed them all, and the next fold took the older ones with the new one's.
    *history, _ = model.calls[-1][1:]
    assert len(history) == 2 * count
    assert summary_route.call_count == 2
    assert len(await read_conversation(api, token)) == KEPT_EXCHANGES


async def test_a_reply_may_cite_an_item_that_the_conversation_named_but_no_tool_acts_on_it(
    api: httpx.AsyncClient,
    embeddings_route: respx.Route,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    kettle = await add_item(api, token, "Electric kettle", purchasePrice=25)
    model = scripted(
        tool_calls(("list_catalog", {"categories": ["bags"]})),
        reply("You have an Electric kettle.", item_ids=[handle(1)]),
        # A write by the handle of an earlier turn alone
        tool_calls(("update_item", {"item": handle(1), "purchase_price": 30})),
        reply("Here it is.", item_ids=[handle(1)], open_item=handle(1)),
    )
    use_model(model)
    await post_message(api, token, "What do I have?")

    response = await post_message(api, token, "Set its price to $30")

    body = answer_of(response)
    assert (body["items"], body["openItemId"]) == (
        [{"id": kettle, "name": "Electric kettle"}],
        kettle,
    )
    [update] = body["toolCalls"]
    assert (update["name"], update["status"]) == ("update_item", "error")
    stored = await api.get(f"/api/items/{kettle}", headers=bearer(token))
    assert stored.json()["purchasePrice"] == 25
    # The earlier answer reached the model with the item's handle
    assert model.calls[2][2].content == (
        f"You have an Electric kettle.\n\nItems named: Electric kettle ({handle(1)})"
    )


async def test_an_item_deleted_since_is_neither_named_nor_cited(
    api: httpx.AsyncClient,
    embeddings_route: respx.Route,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    kettle = await add_item(api, token, "Electric kettle")
    model = scripted(
        tool_calls(("list_catalog", {"categories": ["bags"]})),
        reply("You have an Electric kettle.", item_ids=[handle(1)]),
        reply("It was your Electric kettle.", item_ids=[handle(1)]),
    )
    use_model(model)
    await post_message(api, token, "What do I have?")
    assert (await api.delete(f"/api/items/{kettle}", headers=bearer(token))).status_code == 204
    caplog.clear()

    with caplog.at_level(logging.INFO):
        response = await post_message(api, token, "Which one was it?")

    assert answer_of(response)["items"] == []
    assert log_fields(caplog)["dropped_item_count"] == 1
    assert model.calls[2][2].content == "You have an Electric kettle."


async def test_a_reply_may_cite_an_item_that_the_summary_names(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    use_model: Callable[[BaseChatModel], None],
) -> None:
    token = await create_account(api)
    account = await account_of(db_connection, token)
    kettle = await add_item(api, token, "Electric kettle")
    model = scripted(
        reply("Hello."),
        reply("It is your Electric kettle.", item_ids=[handle(1), handle(2)]),
    )
    use_model(model)
    first = message_body("Hello")
    await api.post(PATH, json=first, headers=bearer(token))
    summary = f"The person asked about their Electric kettle ({handle(1)}) and a pan ({handle(2)})."
    async with db_session(db_connection) as session:
        assert await fold_into_summary(session, account.id, summary, None, [uuid.UUID(first["id"])])
        await session.commit()

    response = await post_message(api, token, "Which kettle was it?")

    # The pan's handle names no item of the catalog.
    assert answer_of(response)["items"] == [{"id": kettle, "name": "Electric kettle"}]
    system, last = model.calls[1]
    assert system.content == system_prompt(CHAT_MODEL, None, (), summary)
    assert last.content == "Which kettle was it?"


async def test_a_message_sent_again_gets_its_stored_answer_and_no_run(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    model = scripted(reply("Two items."), reply("Never reached."))
    use_model(model)
    body = message_body("What do I own?")
    stored = answer_of(await api.post(PATH, json=body, headers=bearer(token)))
    caplog.clear()

    with caplog.at_level(logging.INFO):
        again = await api.post(PATH, json=body, headers=bearer(token))

    assert stream_events(again) == [{"type": "answer", "answer": stored}]
    assert len(model.calls) == 1
    assert await billed_calls(db_connection) == [("chat", CHAT_MODEL, 120, None)]
    assert [message["id"] for message in await read_conversation(api, token)] == [body["id"]]
    assert log_fields(caplog)["repeated"] is True


class CountedClaims(RunningMessages):
    """The register, counting the requests that claimed a message or wait to."""

    def __init__(self) -> None:
        super().__init__()
        self.claims = 0

    async def claim(self, key: MessageKey) -> bool:
        self.claims += 1
        return await super().claim(key)


async def test_a_message_sent_again_while_its_run_goes_on_waits_for_its_answer(
    app: FastAPI,
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    running = CountedClaims()
    app.dependency_overrides[get_running_messages] = lambda: running
    # The run answers once the message has been sent again.
    model = PacedChatModel(
        messages=iter([reply("Two items."), reply("Never reached.")]),
        ready=lambda messages: running.claims == 2,
    )
    use_model(model)
    body = message_body("What do I own?")
    responses: list[httpx.Response] = []

    async def send() -> None:
        responses.append(await api.post(PATH, json=body, headers=bearer(token)))

    with caplog.at_level(logging.INFO):
        async with anyio.create_task_group() as group:
            group.start_soon(send)
            # The first request holds the message before the second is sent.
            while running.claims == 0:
                await anyio.sleep(0.01)
            group.start_soon(send)

    first, again = responses
    assert stream_events(again) == [{"type": "answer", "answer": answer_of(first)}]
    assert len(model.calls) == 1
    assert await billed_calls(db_connection) == [("chat", CHAT_MODEL, 120, None)]
    assert [message["id"] for message in await read_conversation(api, token)] == [body["id"]]
    lines = [
        json.loads(record.getMessage().removeprefix("request "))
        for record in caplog.records
        if record.name == "app.main"
    ]
    marks = [
        (line.get("waited"), line.get("repeated"))
        for line in lines
        if (line["method"], line["path"]) == ("POST", PATH)
    ]
    # In either order: the first request lets the message go before its log line is written.
    assert sorted(marks, key=repr) == [(None, None), (True, True)]


async def test_the_answer_goes_out_when_it_cannot_be_stored(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    account_id = await db_connection.scalar(
        select(SignIn.account_id).where(SignIn.secret_hash == hash_token(token))
    )

    class DeletingModel(ScriptedChatModel):
        """A model that deletes the account during its call: the exchange then violates its
        foreign key, as the usage record does."""

        async def _agenerate(
            self,
            messages: list[BaseMessage],
            stop: list[str] | None = None,
            run_manager: AsyncCallbackManagerForLLMRun | None = None,
            **kwargs: Any,
        ) -> ChatResult:
            await db_connection.execute(delete(Account).where(Account.id == account_id))
            return self._generate(messages, stop)

    use_model(DeletingModel(messages=iter([reply("Two items.")])))

    with caplog.at_level(logging.INFO):
        response = await post_message(api, token, "What do I own?")

    assert answer_of(response)["reply"] == "Two items."
    fields = log_fields(caplog)
    assert (fields["status"], fields["store_error"]) == (200, "IntegrityError")
    assert str(account_id) not in caplog.text


async def test_the_conversation_is_the_accounts_own(
    api: httpx.AsyncClient, use_model: Callable[[BaseChatModel], None]
) -> None:
    token, other_token = await create_account(api), await create_account(api)
    model = scripted(reply("Yours."), reply("Theirs."))
    use_model(model)
    body = message_body("What do I own?")
    assert answer_of(await api.post(PATH, json=body, headers=bearer(token)))["reply"] == "Yours."

    # The same ID in the other account is a message of its own, with no history behind it
    response = await api.post(PATH, json=body, headers=bearer(other_token))

    assert answer_of(response)["reply"] == "Theirs."
    assert [message.content for message in model.calls[1][1:]] == ["What do I own?"]
    assert [m["answer"]["reply"] for m in await read_conversation(api, token)] == ["Yours."]
    assert [m["answer"]["reply"] for m in await read_conversation(api, other_token)] == ["Theirs."]

    # Clearing the other account's conversation leaves this one's
    response = await api.delete(PATH, headers=bearer(other_token))

    assert (response.status_code, response.content) == (204, b"")
    assert await read_conversation(api, other_token) == []
    assert [m["text"] for m in await read_conversation(api, token)] == ["What do I own?"]


async def test_clearing_the_conversation_empties_it_and_the_next_run_starts_afresh(
    api: httpx.AsyncClient, use_model: Callable[[BaseChatModel], None]
) -> None:
    token = await create_account(api)
    model = scripted(reply("Two items."), reply("Nothing yet."))
    use_model(model)
    await post_message(api, token, "What do I own?")

    response = await api.delete(PATH, headers=bearer(token))

    assert response.status_code == 204
    assert await read_conversation(api, token) == []
    await post_message(api, token, "And now?")
    assert [message.content for message in model.calls[1][1:]] == ["And now?"]


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"text": QUESTION}, "missing"),
        ({"id": new_id()}, "missing"),
        ({"id": "boots", "text": QUESTION}, "uuid_parsing"),
        (message_body(model="gpt"), "extra_forbidden"),
        ({"id": new_id(), "text": 5}, "string_type"),
        (message_body("x" * (MAX_MESSAGE_LENGTH + 1)), "string_too_long"),
        (message_body(" \n"), "blank"),
        (message_body("a\x00b"), "nul_character"),
        (message_body(today="tomorrow"), "invalid_date"),
        (message_body(today=20261011), "date_type"),
        (message_body(location={"latitude": 91, "longitude": 0}), "less_than_equal"),
        (message_body(location={"latitude": "56.95", "longitude": 24.11}), "float_type"),
        (message_body(location={"latitude": 56.95}), "missing"),
        (
            message_body(location={"latitude": 56.95, "longitude": 24.11, "accuracy": 10}),
            "extra_forbidden",
        ),
    ],
    ids=[
        "missing-id",
        "missing-text",
        "id-not-a-uuid",
        "unknown-field",
        "number-text",
        "text-too-long",
        "blank",
        "nul",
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
        response = await post_message(api, token, "Anything")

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
    # Nothing of the failed run is stored
    assert await read_conversation(api, token) == []


def test_without_a_key_the_assistant_is_not_configured_and_calls_nobody(
    make_settings: Callable[..., Settings],
) -> None:
    # The route fails before its first query, so this app needs no database.
    app = without_accounts(create_app(make_settings(openrouter_api_key=None)))

    # With no route mocked, any request would fail the test.
    with TestClient(app, base_url=LOCAL_URL) as client, respx.mock:
        response = client.post(PATH, json=message_body(), headers=CLIENT_HEADERS)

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

    response = await post_message(api, token, "Where are my boots?")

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
        response = await post_message(api, token, "Where are my brown boots?")

    assert answer_of(response)["reply"] == "Your boots are in the catalog."
    fields = log_fields(caplog)
    assert {
        key: value for key, value in fields.items() if key not in ("request_id", "latency_ms")
    } == {
        "method": "POST",
        "path": PATH,
        "status": 200,
        "history_count": 0,
        "has_summary": False,
        "person_note_count": 0,
        "model": CHAT_MODEL,
        "model_call_count": 2,
        "tool_call_count": 1,
        "reply_length": len("Your boots are in the catalog."),
        "asked_question": True,
        "dropped_item_count": 1,
        "dropped_chunk_count": 1,
        "needs_location": False,
        "offers_before_you_buy": False,
        "opens_item": False,
    }
    for text in (
        "Where are my brown boots?",
        "footwear",
        "Brown Chelsea boots",
        "Which boots",
        "not-an-id",
    ):
        assert text not in caplog.text


async def test_no_transaction_is_open_while_the_assistant_waits_for_the_model(
    app: FastAPI, api: httpx.AsyncClient
) -> None:
    """With the real client on the model that the app built at startup."""
    token = await create_account(api)
    await add_item(api, token, "Canvas tote bag")
    app.dependency_overrides[get_knowledge_store] = lambda: None
    # A session gives its connection back to the pool as its transaction ends, so a connection
    # that is out of the pool of the app's engine is an open transaction of the app.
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
        open_during_call.append(app.state.engine.pool.checkedout() > 0)
        return httpx.Response(200, json=next(answers))

    with respx.mock:
        respx.post(OPENROUTER_URL).mock(side_effect=answer)
        response = await post_message(api, token, "What do I own?")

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
    app.state.tracing = tracing_through(client)
    use_model(scripted(reply("Nothing yet.")))

    response = await post_message(api, token, "What do I own?")

    assert answer_of(response)["reply"] == "Nothing yet."
    (root,) = client.roots()
    assert root["id"] == uuid.UUID(response.headers["X-Request-ID"])
    assert (root["name"], root["session_name"]) == ("assistant", "loot-explorer")
    assert root["inputs"]["messages"][0].content == "What do I own?"


async def test_the_notes_about_the_person_reach_the_prompt_and_stay_out_of_the_log(
    api: httpx.AsyncClient,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    suitcase = await add_item(api, token, "Navy hard-shell suitcase")
    notes = [
        note("I cycle to work every day", "user"),
        note("I keep this suitcase for work trips", "decluttering", suitcase),
    ]
    profile = await api.put("/api/profile", json={"notes": notes}, headers=bearer(token))
    assert profile.status_code == 200
    model = scripted(reply("Your suitcase is ready."))
    use_model(model)

    with caplog.at_level(logging.INFO):
        response = await post_message(api, token, "What do I take on a trip?")

    assert answer_of(response)["reply"] == "Your suitcase is ready."
    system = model.calls[0][0]
    assert isinstance(system, SystemMessage)
    assert system.content == system_prompt(
        CHAT_MODEL,
        None,
        [
            PersonNote("I cycle to work every day"),
            PersonNote("I keep this suitcase for work trips", "Navy hard-shell suitcase"),
        ],
    )
    # The linked item goes by its name: only a tool's result gives the model a handle to cite.
    assert handle(1) not in str(system.content)
    assert log_fields(caplog)["person_note_count"] == 2
    for text in ("cycle to work", "work trips"):
        assert text not in caplog.text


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

    response = await post_message(
        api,
        token,
        "What should I wear tomorrow?",
        today=today.isoformat(),
        location={"latitude": 56.95, "longitude": 24.11},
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
    [window] = body["weather"]
    assert window == {
        "day": tomorrow,
        "part": None,
        "hours": window["hours"],
        "temperatureC": {"min": 10, "max": 10},
        "precipitationHours": None,
        "windGustMaxKmh": window["windGustMaxKmh"],
        "weather": "overcast",
    }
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

    response = await post_message(api, token, "What should I wear tomorrow?")

    body = answer_of(response)
    assert (body["reply"], body["needsLocation"]) == ("I need your location or a place.", True)
    assert body["weather"] == []
    [call] = body["toolCalls"]
    assert (call["status"], call["summary"]) == ("error", "failed")
    assert json.loads(str(model.calls[1][-1].content)) == {
        "error": "No location: the question names no place, and the user has not shared their "
        "location. Say that you need the user's location or a place."
    }


async def test_a_request_to_change_an_item_changes_it_and_opens_it(
    api: httpx.AsyncClient,
    use_model: Callable[[BaseChatModel], None],
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    kettle = await add_item(api, token, "Kettle", category="kitchen", purchasePrice=40)
    model = scripted(
        tool_calls(("list_catalog", {"categories": ["kitchen"]})),
        tool_calls(("update_item", {"item": handle(1), "purchase_price": 30})),
        reply("The kettle's price is $30 now, down from $40.", open_item=handle(1)),
    )
    use_model(model)

    with caplog.at_level(logging.INFO):
        response = await post_message(api, token, "Set the kettle's price to $30")

    body = answer_of(response)
    assert body["openItemId"] == kettle
    assert [item["id"] for item in body["items"]] == [kettle]
    _, update = body["toolCalls"]
    assert (update["name"], update["status"], update["summary"]) == (
        "update_item",
        "ok",
        "Kettle: price",
    )
    assert update["arguments"] == {"item": handle(1), "purchase_price": 30}
    stored = await api.get(f"/api/items/{kettle}", headers=bearer(token))
    assert stored.json()["purchasePrice"] == 30
    assert log_fields(caplog)["opens_item"] is True


async def test_a_change_that_the_message_fits_to_two_items_changes_neither(
    api: httpx.AsyncClient, use_model: Callable[[BaseChatModel], None]
) -> None:
    token = await create_account(api)
    electric = await add_item(api, token, "Electric kettle", category="kitchen", purchasePrice=40)
    await add_item(api, token, "Enamel stovetop kettle", category="kitchen", purchasePrice=35)
    model = scripted(
        tool_calls(("list_catalog", {"categories": ["kitchen"]})),
        tool_calls(("update_item", {"item": handle(1), "purchase_price": 30})),
        reply("Which kettle?", item_ids=[handle(1), handle(2)]),
    )
    use_model(model)

    body = answer_of(await post_message(api, token, "Set the kettle's price to $30"))

    _, update = body["toolCalls"]
    assert (update["name"], update["status"]) == ("update_item", "error")
    # The route hands the tool the message, by whose words it found two kettles
    assert json.loads(str(model.calls[2][-1].content)) == {
        "error": f"The user's words fit more than one item of this turn: Electric kettle "
        f"({handle(1)}), Enamel stovetop kettle ({handle(2)}). Nothing was changed: ask the user "
        "which one they mean, with these IDs in item_ids."
    }
    stored = await api.get(f"/api/items/{electric}", headers=bearer(token))
    assert stored.json()["purchasePrice"] == 40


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
        response = await post_message(api, token, "I'm thinking of buying a black rain jacket")

    body = answer_of(response)
    thing = {
        "name": "Black rain jacket",
        "notes": ["A light waterproof shell for cycling."],
        "functions": [],
        "category": "clothing",
        "colors": ["black"],
        "purchasePrice": 89,
    }
    assert (body["purchase"], body["replaceable"]) == (thing, None)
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

    response = await post_message(api, token, "What do I own?")

    assert response.content.isascii()
    assert json.dumps(text).encode() in response.content
    assert answer_of(response)["reply"] == text
    # Stored with the replacement character, which UTF-8 can encode
    [stored] = await read_conversation(api, token)
    assert stored["answer"]["reply"] == "Tote \ufffd bag"


def stream_headers(token: str) -> dict[str, str]:
    return {**CLIENT_HEADERS, **bearer(token)}


def tool_results(messages: list[BaseMessage]) -> int:
    return sum(isinstance(message, ToolMessage) for message in messages)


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

    await stream_over_asgi(app, PATH, message_body(), stream_headers(token), events)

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
        await stream_over_asgi(app, PATH, message_body(), stream_headers(token), [], leave)

    assert model.cancelled_calls == 1
    assert await billed_calls(db_connection) == [("chat", CHAT_MODEL, 120, None)]
    fields = log_fields(caplog)
    assert {
        key: fields[key]
        for key in ("status", "cancelled", "history_count", "model_call_count", "tool_call_count")
    } == {
        "status": 200,
        "cancelled": True,
        "history_count": 0,
        "model_call_count": 1,
        "tool_call_count": 1,
    }
