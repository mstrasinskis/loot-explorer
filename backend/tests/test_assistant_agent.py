"""The assistant's agent with a scripted model on the test database: the tool calls and their
results, the grounding check, the help with the app, the thing of a purchase, the clarifying
question, the limits, an answer without the reply tool, the model's errors, what a run bills, and
the trace that a tracer gets. Two tests run the real client against a mocked OpenRouter.
tests/test_assistant_replaceable.py has the search for replaceable things."""

import itertools
import json
import math
import time
import uuid
from collections.abc import AsyncIterator, Callable
from datetime import date
from typing import Any

import httpx
import pytest
import respx
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatResult
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.assistant import agent as agent_module
from app.assistant.agent import (
    MODEL_CALL_LIMIT,
    TOOL_CALL_LIMIT,
    Answer,
    build_assistant_model,
    stream_assistant,
)
from app.assistant.prompt import ASSISTANT_TUNINGS, PERSON_SECTION, SYSTEM_PROMPT, PersonNote
from app.assistant.tools import Billed, ToolContext
from app.before_you_buy.thing import BeforeYouBuyThing
from app.catalog.fields import MAX_NOTE_LENGTH
from app.catalog.service import find_item
from app.config import Settings
from app.errors import ApiError
from app.knowledge.chunking import chunk_library
from app.knowledge.ingest import chunk_id
from app.llm.chat import ChatModel
from app.llm.embeddings import OpenRouterEmbeddings
from app.llm.tuning import Tuning
from tests.assistant import (
    CHAT_USAGE,
    EMBEDDING_USAGE_RECORD,
    SEED_HANDLES,
    ScriptedChatModel,
    as_chat_model,
    completion_with_tool_call,
    ingest_fixture_library,
    load_seed_account,
    make_context,
    reply,
    scripted,
    stranger,
    tool_calls,
)
from tests.conftest import TEST_API_KEY, db_session
from tests.helpers import EMBEDDING_MODEL, OPENROUTER_URL
from tests.knowledge import LIBRARY, SETTING
from tests.tracing import RecordingClient, tracing_through

pytestmark = pytest.mark.anyio

SEED = "5eed0000-0000-4000-8000-0000000000"
# The seed's footwear, in the order of their names, which list_catalog uses
SHOES = [f"{SEED}20", f"{SEED}21", f"{SEED}19"]
# Their handles, which the tools list them by and the model cites, and the wardrobe's
SHOE_HANDLES = [SEED_HANDLES[item_id] for item_id in SHOES]
WARDROBE_HANDLE = SEED_HANDLES[f"{SEED}01"]
TOOL_NAMES = [
    "search_catalog",
    "list_catalog",
    "search_knowledge_base",
    "search_help",
    "summarize_catalog",
    "get_weather",
    "find_replaceable",
    "update_item",
]


@pytest.fixture
async def embeddings(make_settings: Callable[..., Settings]) -> AsyncIterator[OpenRouterEmbeddings]:
    async with httpx.AsyncClient() as http_client:
        yield OpenRouterEmbeddings(http_client, make_settings())


@pytest.fixture
async def context(
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    embeddings: OpenRouterEmbeddings,
    embeddings_route: respx.Route,
) -> ToolContext:
    account = await load_seed_account(db_connection, make_settings())
    return make_context(db_connection, account, embeddings)


async def run_assistant(
    model: ChatModel,
    settings: Settings,
    context: ToolContext,
    messages: list[BaseMessage],
    **options: Any,
) -> Answer:
    """The grounded answer of `stream_assistant()`, its last event."""
    events = [
        event async for event in stream_assistant(model, settings, context, messages, **options)
    ]
    assert isinstance(events[-1], Answer)
    return events[-1]


async def ask(
    model: BaseChatModel | ChatModel, settings: Settings, context: ToolContext, *texts: str
) -> Answer:
    """Run the agent on a conversation of `texts`, the user's and the assistant's in turn."""
    messages: list[BaseMessage] = [
        HumanMessage(text) if index % 2 == 0 else AIMessage(text)
        for index, text in enumerate(texts)
    ]
    return await run_assistant(as_chat_model(model), settings, context, messages)


def last_tool_message(call: list[BaseMessage]) -> ToolMessage:
    message = call[-1]
    assert isinstance(message, ToolMessage)
    return message


def texts_of(messages: list[BaseMessage]) -> list[tuple[str, str]]:
    """Each message's type and text. The agent gives the messages IDs, so they never equal
    the test's."""
    return [(type(message).__name__, str(message.content)) for message in messages]


async def test_the_agent_answers_from_the_tools(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    model = scripted(
        tool_calls(("list_catalog", {"categories": ["footwear"]})),
        reply("You have three pairs of shoes.", item_ids=SHOE_HANDLES),
    )

    answer = await ask(model, make_settings(), context, "Show me all my shoes")

    assert answer == Answer(
        reply="You have three pairs of shoes.",
        question=None,
        item_ids=[uuid.UUID(item_id) for item_id in SHOES],
        chunk_ids=[],
        purchase=None,
        open_item=None,
        dropped_item_ids=[],
        dropped_chunk_ids=[],
    )
    assert model.tool_names == [*TOOL_NAMES, "AssistantReply"]
    assert model.tool_choice == "any"
    first, second = model.calls
    assert texts_of(first) == [
        ("SystemMessage", SYSTEM_PROMPT),
        ("HumanMessage", "Show me all my shoes"),
    ]
    result = last_tool_message(second)
    assert result.name == "list_catalog"
    assert [item["id"] for item in json.loads(str(result.content))["items"]] == SHOE_HANDLES
    assert [(call.name, call.status) for call in context.trace.calls] == [("list_catalog", "ok")]
    assert context.trace.model_calls == 2
    assert context.trace.billed == [Billed("chat", CHAT_USAGE, None)] * 2


async def test_the_conversation_reaches_the_model(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    model = scripted(reply("The red ones."))

    await ask(model, make_settings(), context, "Show my shoes", "Which color?", "Red")

    assert texts_of(model.calls[0][1:]) == [
        ("HumanMessage", "Show my shoes"),
        ("AIMessage", "Which color?"),
        ("HumanMessage", "Red"),
    ]


async def test_invented_and_miscopied_ids_are_dropped(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    """A UUID, plain text, a handle with a digit changed, whose letter no longer fits, and the
    handle of an item that no tool returned this turn, the wardrobe's, are dropped. A handle
    in lower case, and a repeated one, cite their item once."""
    invented = str(uuid.uuid4())
    digits, letter = SHOE_HANDLES[0][:-1], SHOE_HANDLES[0][-1]
    miscopied = f"{int(digits) + 1}{letter}"
    model = scripted(
        tool_calls(("list_catalog", {"categories": ["footwear"]})),
        reply(
            "Here they are.",
            item_ids=[
                SHOE_HANDLES[0],
                invented,
                "not-an-id",
                miscopied,
                WARDROBE_HANDLE,
                SHOE_HANDLES[0].lower(),
                SHOE_HANDLES[2],
            ],
            chunk_ids=[invented],
        ),
    )

    answer = await ask(model, make_settings(), context, "Show me all my shoes")

    assert answer.item_ids == [uuid.UUID(SHOES[0]), uuid.UUID(SHOES[2])]
    assert answer.chunk_ids == []
    assert answer.dropped_item_ids == [invented, "not-an-id", miscopied, WARDROBE_HANDLE]
    assert answer.dropped_chunk_ids == [invented]


async def test_the_item_to_open_stands_only_when_a_tool_returned_it_and_is_cited(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    list_footwear = ("list_catalog", {"categories": ["footwear"]})
    returned = scripted(
        tool_calls(list_footwear), reply("Here are your boots.", open_item=SHOE_HANDLES[0])
    )
    unreturned = scripted(
        tool_calls(list_footwear),
        reply("Here it is.", item_ids=[SHOE_HANDLES[1]], open_item=WARDROBE_HANDLE),
    )

    opened = await ask(returned, make_settings(), context, "Open my boots")
    not_opened = await ask(unreturned, make_settings(), context, "Open my wardrobe")

    # The open item joins the cited items, so that the chat shows its card too
    assert (opened.open_item, opened.item_ids) == (uuid.UUID(SHOES[0]), [uuid.UUID(SHOES[0])])
    assert (not_opened.open_item, not_opened.item_ids) == (None, [uuid.UUID(SHOES[1])])
    assert not_opened.dropped_item_ids == [WARDROBE_HANDLE]


async def test_a_change_goes_through_update_item_and_opens_the_item(
    make_settings: Callable[..., Settings], context: ToolContext, db_connection: AsyncConnection
) -> None:
    model = scripted(
        tool_calls(("list_catalog", {"categories": ["footwear"]})),
        tool_calls(("update_item", {"item": SHOE_HANDLES[0], "purchase_price": 95})),
        reply("Done: the price is $95 now.", item_ids=[SHOE_HANDLES[0]], open_item=SHOE_HANDLES[0]),
    )

    answer = await ask(model, make_settings(), context, "Set the price of my boots to $95")

    assert (answer.open_item, answer.item_ids) == (uuid.UUID(SHOES[0]), [uuid.UUID(SHOES[0])])
    result = json.loads(str(last_tool_message(model.calls[2]).content))
    assert result["changed"]["purchasePrice"]["to"] == 95
    assert [(call.name, call.status) for call in context.trace.calls] == [
        ("list_catalog", "ok"),
        ("update_item", "ok"),
    ]
    async with db_session(db_connection) as session:
        item = await find_item(session, context.account_id, uuid.UUID(SHOES[0]))
    assert item is not None
    assert item.purchase_price == 95


async def test_the_thing_of_a_purchase_comes_repaired(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    """Its text on one line, trimmed and clipped, without a NUL character or an unpaired
    surrogate, blank and repeated notes left out, the category and the colors in lower case,
    and unknown and repeated colors left out, three at most."""
    purchase = {
        "name": "  Black\x00 rain\n jacket\ud800 ",
        "category": " Clothing",
        "colors": ["Black", "charcoal", "black", "navy", "olive", "gray"],
        "notes": ["A light   shell.", "  ", "A light shell.", "x" * 600],
        "price": 89.5,
    }
    model = scripted(reply("The app can think it over with you.", purchase=purchase))

    answer = await ask(model, make_settings(), context, "I want a black rain jacket")

    assert answer.purchase == BeforeYouBuyThing(
        name="Black rain jacket?",
        notes=["A light shell.", "x" * MAX_NOTE_LENGTH],
        category="clothing",
        colors=["black", "navy", "olive"],
        purchase_price=89.5,
    )


KETTLE = BeforeYouBuyThing(
    name="Kettle", notes=[], category="kitchen", colors=[], purchase_price=None
)


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({}, KETTLE),
        # Without a name, nothing is offered.
        ({"name": " \n "}, None),
        ({"category": "gadgets"}, KETTLE.model_copy(update={"category": "other"})),
        # A price that is not a finite number of zero or more is unknown.
        ({"price": -5}, KETTLE),
        ({"price": math.inf}, KETTLE),
        ({"price": math.nan}, KETTLE),
        ({"price": 0}, KETTLE.model_copy(update={"purchase_price": 0})),
    ],
)
async def test_a_purchase_without_a_name_is_not_offered_and_a_bad_price_is_unknown(
    make_settings: Callable[..., Settings],
    context: ToolContext,
    fields: dict[str, Any],
    expected: BeforeYouBuyThing | None,
) -> None:
    purchase = {"name": "Kettle", "category": "kitchen"} | fields
    model = scripted(reply("The app can think it over with you.", purchase=purchase))

    answer = await ask(model, make_settings(), context, "Should I buy a kettle?")

    assert answer.purchase == expected


async def test_a_cited_chunk_comes_through(
    make_settings: Callable[..., Settings],
    db_engine: AsyncEngine,
    db_connection: AsyncConnection,
    embeddings: OpenRouterEmbeddings,
    embeddings_route: respx.Route,
) -> None:
    store = await ingest_fixture_library(db_engine, embeddings, embeddings_route)
    context = make_context(db_connection, stranger(), embeddings, store)
    chunks = {chunk.section_path: chunk for chunk in chunk_library(LIBRARY, SETTING)}
    rack = chunk_id(chunks["Drying wool > Drying on a rack"], EMBEDDING_MODEL)
    model = scripted(
        tool_calls(("search_knowledge_base", {"question": "drying a sweater on a rack"})),
        # The rack's handle, as a model may copy it, its UUID, which the model was never shown,
        # and a handle that the search did not give
        reply("Dry it flat on a mesh rack.", chunk_ids=[" c1", str(rack), "C9"]),
    )

    answer = await ask(model, make_settings(), context, "How do I dry my sweater?")

    assert context.trace.chunk_handles["C1"] == rack
    assert answer.chunk_ids == [rack]
    assert answer.dropped_chunk_ids == [str(rack), "C9"]
    assert context.trace.chunks[rack].title == "Caring for wool sweaters"
    assert context.trace.billed == [
        Billed("chat", CHAT_USAGE, None),
        Billed("embedding", EMBEDDING_USAGE_RECORD, None),
        Billed("chat", CHAT_USAGE, None),
    ]


async def test_a_how_to_question_gets_the_help_and_changes_nothing(
    make_settings: Callable[..., Settings],
    db_engine: AsyncEngine,
    db_connection: AsyncConnection,
    embeddings: OpenRouterEmbeddings,
    embeddings_route: respx.Route,
) -> None:
    store = await ingest_fixture_library(db_engine, embeddings, embeddings_route)
    account = await load_seed_account(db_connection, make_settings())
    context = make_context(db_connection, account, embeddings, store)
    chunks = {chunk.section_path: chunk for chunk in chunk_library(LIBRARY, SETTING)}
    deleting = chunk_id(chunks["Deleting a thing"], EMBEDDING_MODEL)
    model = scripted(
        tool_calls(("search_help", {"question": "How do I delete my boots?"})),
        reply("Open the boots, then press the bin at the foot of the card.", chunk_ids=["C1"]),
    )
    async with db_session(db_connection) as session:
        boots = await find_item(session, account.id, uuid.UUID(SHOES[0]))
        assert boots is not None
        before = (boots.name, boots.purchase_price, boots.days_between_uses)

    answer = await ask(model, make_settings(), context, "How do I delete my boots?")

    # The help alone is searched, and nothing is written: the question asks how, not for it.
    assert [(call.name, call.status, call.summary) for call in context.trace.calls] == [
        ("search_help", "ok", "2 chunks")
    ]
    result = json.loads(str(last_tool_message(model.calls[1]).content))
    assert {chunk["document"] for chunk in result["chunks"]} == {"Using the chat"}
    assert [chunk["id"] for chunk in result["chunks"]] == ["C1", "C2"]
    assert answer.chunk_ids == [deleting]
    assert context.trace.chunks[deleting].kind == "help"
    assert (answer.item_ids, answer.open_item) == ([], None)
    async with db_session(db_connection) as session:
        boots = await find_item(session, account.id, uuid.UUID(SHOES[0]))
        assert boots is not None
        assert (boots.name, boots.purchase_price, boots.days_between_uses) == before


async def test_a_clarifying_question_comes_through(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    model = scripted(reply("I can list them by color or by category.", question="Which one?"))

    answer = await ask(model, make_settings(), context, "Show my things")

    assert (answer.reply, answer.question) == (
        "I can list them by color or by category.",
        "Which one?",
    )


async def test_the_model_call_limit_ends_the_run(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    # A new message each time: the agent runs a tool call with a given ID only once.
    endless = (tool_calls(("summarize_catalog", {})) for _ in itertools.count())
    model = ScriptedChatModel(messages=endless)

    with pytest.raises(ApiError) as error:
        await ask(model, make_settings(), context, "Loop forever")

    assert error.value.code == "call_limit_exceeded"
    assert context.trace.model_calls == MODEL_CALL_LIMIT
    assert len(context.trace.calls) == MODEL_CALL_LIMIT
    assert len(context.trace.billed) == MODEL_CALL_LIMIT


async def test_the_tool_call_limit_ends_the_run(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    calls = [("summarize_catalog", {})] * (TOOL_CALL_LIMIT + 1)
    model = scripted(tool_calls(*calls), reply("Never reached."))

    with pytest.raises(ApiError) as error:
        await ask(model, make_settings(), context, "Everything at once")

    assert error.value.code == "call_limit_exceeded"
    assert (context.trace.model_calls, context.trace.calls) == (1, [])


async def test_an_answer_without_the_reply_tool_is_invalid_model_output(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    model = scripted(
        tool_calls(("summarize_catalog", {})),
        AIMessage(content="Free text, which tool_choice forbids."),
    )

    with pytest.raises(ApiError) as error:
        await ask(model, make_settings(), context, "Anything")

    assert (error.value.code, error.value.message) == (
        "invalid_model_output",
        "The model answered without the reply tool.",
    )
    assert (context.trace.model_calls, len(context.trace.calls)) == (2, 1)


async def test_a_reply_that_fails_validation_goes_back_to_the_model(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    model = scripted(
        tool_calls(("AssistantReply", {"reply": 5, "item_ids": "not a list"})),
        reply("Fixed."),
    )

    answer = await ask(model, make_settings(), context, "Anything")

    assert answer.reply == "Fixed."
    retry = last_tool_message(model.calls[1])
    assert retry.name == "AssistantReply"
    assert "validation error" in str(retry.content)


async def test_a_failed_model_call_keeps_what_the_run_billed(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    model = scripted(tool_calls(("summarize_catalog", {})), httpx.ConnectError("refused"))

    with pytest.raises(ApiError) as error:
        await ask(model, make_settings(), context, "What do I own?")

    assert (error.value.code, error.value.message) == (
        "provider_error",
        "OpenRouter request failed: ConnectError",
    )
    assert context.trace.billed == [Billed("chat", CHAT_USAGE, None)]
    assert [call.name for call in context.trace.calls] == ["summarize_catalog"]


async def test_a_model_calls_timeout_is_a_provider_timeout(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    model = scripted(httpx.ReadTimeout("slow"))

    with pytest.raises(ApiError) as error:
        await ask(model, make_settings(), context, "Anything")

    assert error.value.code == "provider_timeout"


class SlowModel(ScriptedChatModel):
    def _generate(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> ChatResult:
        time.sleep(0.2)
        return super()._generate(messages, *args, **kwargs)


async def test_the_runs_deadline_is_a_provider_timeout(
    make_settings: Callable[..., Settings], context: ToolContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(agent_module, "RUN_TIMEOUT_SECONDS", 0.05)
    model = SlowModel(messages=iter([reply("Too late.")]))

    with pytest.raises(ApiError) as error:
        await ask(model, make_settings(), context, "Anything")

    assert error.value.code == "provider_timeout"
    assert "0.05 seconds" in error.value.message


async def test_the_real_client_answers_through_the_reply_tool(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    settings = make_settings()
    async with httpx.AsyncClient(timeout=60) as http_client:
        model = build_assistant_model(
            http_client, settings, settings.chat_model, timeout_seconds=10
        )
        with respx.mock:
            route = respx.post(OPENROUTER_URL).mock(
                side_effect=[
                    httpx.Response(
                        200,
                        json=completion_with_tool_call(
                            "list_catalog", {"categories": ["footwear"]}
                        ),
                    ),
                    httpx.Response(
                        200,
                        json=completion_with_tool_call(
                            "AssistantReply", {"reply": "Three pairs.", "item_ids": SHOE_HANDLES}
                        ),
                    ),
                ]
            )
            answer = await ask(model, settings, context, "Show me all my shoes")

    assert (answer.reply, answer.item_ids) == (
        "Three pairs.",
        [uuid.UUID(item_id) for item_id in SHOES],
    )
    first, second = (json.loads(call.request.content) for call in route.calls)
    assert first["messages"][0] == {"role": "system", "content": SYSTEM_PROMPT}
    assert first["messages"][1] == {"role": "user", "content": "Show me all my shoes"}
    assert [tool["function"]["name"] for tool in first["tools"]] == [
        *TOOL_NAMES,
        "AssistantReply",
    ]
    assert first["tool_choice"] == "required"
    assert first["reasoning"] == {"effort": "none"}
    assert first["provider"] == {"require_parameters": True}
    assert second["messages"][-1]["role"] == "tool"
    assert [
        item["id"] for item in json.loads(second["messages"][-1]["content"])["items"]
    ] == SHOE_HANDLES
    assert context.trace.model_calls == 2
    assert context.trace.billed[0].kind == "chat"
    assert context.trace.billed[0].usage.total_tokens == 2270


async def first_request(settings: Settings, context: ToolContext) -> dict[str, Any]:
    """What the assistant's model, as the app builds it, sends for a question."""
    async with httpx.AsyncClient(timeout=60) as http_client:
        model = build_assistant_model(
            http_client, settings, settings.chat_model, timeout_seconds=10
        )
        with respx.mock:
            route = respx.post(OPENROUTER_URL).respond(
                json=completion_with_tool_call("AssistantReply", {"reply": "Nothing yet."})
            )
            await ask(model, settings, context, "What do I own?")
    sent: dict[str, Any] = json.loads(route.calls.last.request.content)
    return sent


async def test_a_model_with_a_tuning_of_its_own_gets_its_prompt_and_its_effort(
    make_settings: Callable[..., Settings], context: ToolContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(
        ASSISTANT_TUNINGS, "another/model", Tuning(prompt="Another prompt.", reasoning_effort="low")
    )

    sent = await first_request(make_settings(chat_model="another/model"), context)

    assert sent["model"] == "another/model"
    assert sent["messages"][0] == {"role": "system", "content": "Another prompt."}
    assert sent["reasoning"] == {"effort": "low"}


async def test_a_model_without_a_tuning_runs_on_the_default_models_prompt_at_its_own_effort(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    sent = await first_request(make_settings(chat_model="another/model"), context)

    assert sent["model"] == "another/model"
    assert sent["messages"][0] == {"role": "system", "content": SYSTEM_PROMPT}
    # The default's `none` would fail on a model whose reasoning cannot be turned off.
    assert "reasoning" not in sent


async def test_a_failed_response_of_the_real_client_is_a_provider_error(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    settings = make_settings()
    async with httpx.AsyncClient(timeout=60) as http_client:
        model = build_assistant_model(
            http_client, settings, settings.chat_model, timeout_seconds=10
        )
        with respx.mock:
            respx.post(OPENROUTER_URL).respond(
                502, json={"error": {"code": 502, "message": "Bad gateway"}}
            )
            with pytest.raises(ApiError) as error:
                await ask(model, settings, context, "Anything")

    assert (error.value.code, error.value.message) == (
        "provider_error",
        "OpenRouter returned HTTP 502: Bad gateway",
    )
    assert context.trace.model_calls == 0


async def test_a_spent_credit_of_the_real_client_is_out_of_credit(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    settings = make_settings()
    async with httpx.AsyncClient(timeout=60) as http_client:
        model = build_assistant_model(
            http_client, settings, settings.chat_model, timeout_seconds=10
        )
        with respx.mock:
            respx.post(OPENROUTER_URL).respond(
                402, json={"error": {"code": 402, "message": "Insufficient credits"}}
            )
            with pytest.raises(ApiError) as error:
                await ask(model, settings, context, "Anything")

    assert (error.value.code, error.value.message) == (
        "out_of_credit",
        "OpenRouter returned HTTP 402: Insufficient credits",
    )


async def test_a_tracer_gets_the_run_as_a_tree_under_the_given_id(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    model = scripted(
        tool_calls(("list_catalog", {"categories": ["footwear"]})),
        reply("You have three pairs of shoes.", item_ids=SHOE_HANDLES),
    )
    client = RecordingClient()
    run_id = uuid.uuid4()

    await run_assistant(
        as_chat_model(model),
        make_settings(),
        context,
        [HumanMessage("Show me all my shoes")],
        tracer=tracing_through(client).tracer({"case": "shoes"}),
        run_id=run_id,
    )

    root, *children = client.tree(run_id)
    assert (root["id"], root["name"], root["run_type"]) == (run_id, "assistant", "chain")
    assert {run["session_name"] for run in client.tree(run_id)} == {"loot-explorer"}
    assert {run["extra"]["metadata"]["case"] for run in client.tree(run_id)} == {"shoes"}
    # The model calls and the tool call, with what they got
    calls = [(run["run_type"], run["name"]) for run in children if run["run_type"] != "chain"]
    assert calls == [
        ("llm", "ScriptedChatModel"),
        ("tool", "list_catalog"),
        ("llm", "ScriptedChatModel"),
    ]
    tool_run = next(run for run in children if run["run_type"] == "tool")
    assert tool_run["inputs"] == {"categories": ["footwear"]}
    ended = {run["run_id"]: run for run in client.updated}
    result = ended[tool_run["id"]]["outputs"]["output"]
    assert isinstance(result, ToolMessage)
    assert [item["id"] for item in json.loads(str(result.content))["items"]] == SHOE_HANDLES
    assert ended[run_id]["outputs"]["structured_response"].reply == "You have three pairs of shoes."
    assert client.flushed == []


async def test_a_trace_of_the_real_client_holds_no_key_and_no_account(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    settings = make_settings()
    client = RecordingClient()
    async with httpx.AsyncClient(timeout=60) as http_client:
        model = build_assistant_model(
            http_client, settings, settings.chat_model, timeout_seconds=10
        )
        with respx.mock:
            respx.post(OPENROUTER_URL).mock(
                side_effect=[
                    httpx.Response(
                        200,
                        json=completion_with_tool_call(
                            "list_catalog", {"categories": ["footwear"]}
                        ),
                    ),
                    httpx.Response(
                        200,
                        json=completion_with_tool_call(
                            "AssistantReply", {"reply": "Three pairs.", "item_ids": SHOE_HANDLES}
                        ),
                    ),
                ]
            )
            await run_assistant(
                as_chat_model(model),
                settings,
                context,
                [HumanMessage("Show me all my shoes")],
                tracer=tracing_through(client).tracer(),
            )

    sent = json.dumps([*client.created, *client.updated], default=str)
    assert "Show me all my shoes" in sent
    assert SHOE_HANDLES[0] in sent
    assert TEST_API_KEY not in sent
    assert str(context.account_id) not in sent


async def test_the_date_of_today_goes_to_the_end_of_the_prompt(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    model = scripted(reply("Nothing yet."))

    await run_assistant(
        as_chat_model(model),
        make_settings(),
        context,
        [HumanMessage("What do I own?")],
        today=date(2026, 10, 11),
    )

    [(kind, text), _] = texts_of(model.calls[0])
    assert (kind, text) == (
        "SystemMessage",
        SYSTEM_PROMPT + "\n# Today\n\nToday is Sunday, 2026-10-11, where the user is.\n",
    )


async def test_the_notes_about_the_user_go_before_the_date_of_today(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    model = scripted(reply("Nothing yet."))
    person = [
        PersonNote("I cycle to work every day."),
        PersonNote("I keep this suitcase for work trips.", "Navy hard-shell suitcase"),
    ]

    await run_assistant(
        as_chat_model(model),
        make_settings(),
        context,
        [HumanMessage("What do I own?")],
        today=date(2026, 10, 11),
        person=person,
    )

    [(kind, text), _] = texts_of(model.calls[0])
    assert PERSON_SECTION.startswith("# About the user\n\n")
    assert (kind, text) == (
        "SystemMessage",
        SYSTEM_PROMPT
        + "\n"
        + PERSON_SECTION
        + "- I cycle to work every day.\n"
        + "- I keep this suitcase for work trips. (about Navy hard-shell suitcase)\n"
        + "\n# Today\n\nToday is Sunday, 2026-10-11, where the user is.\n",
    )


async def test_a_prompt_without_notes_about_the_user_has_no_section_for_them(
    make_settings: Callable[..., Settings], context: ToolContext
) -> None:
    model = scripted(reply("Nothing yet."))

    await run_assistant(
        as_chat_model(model), make_settings(), context, [HumanMessage("What do I own?")], person=[]
    )

    [(kind, text), _] = texts_of(model.calls[0])
    assert (kind, text) == ("SystemMessage", SYSTEM_PROMPT)
    assert "# About the user" not in SYSTEM_PROMPT
