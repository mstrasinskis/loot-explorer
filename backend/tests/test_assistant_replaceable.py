"""The search for replaceable things through the assistant
(docs/adr/0036-decluttering-in-the-chat.md): the tool `find_replaceable` and what it notes for
the answer, the run's stream with the search's progress and its time, and the API's answer with
the groups, stored with the exchange and replayed to the model as text. The judge answers on
OpenRouter's mocked route, and the agent's model is scripted."""

import json
import logging
import time
from collections.abc import Callable
from typing import Any

import anyio
import httpx
import pytest
import respx
from fastapi import FastAPI
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.assistant import agent as agent_module
from app.assistant.agent import Answer, stream_assistant
from app.assistant.tools import Billed, ToolCall, ToolContext, build_tools
from app.catalog.handles import handle
from app.config import Settings
from app.decluttering import search as search_module
from app.decluttering.search import Found, Progress
from app.errors import ApiError
from app.knowledge.store import get_knowledge_store
from app.llm.chat import get_chat_model
from app.llm.embeddings import OpenRouterEmbeddings
from app.models import UsageRecord
from tests.assistant import (
    PacedChatModel,
    as_chat_model,
    make_context,
    reply,
    scripted,
    tool_calls,
)
from tests.conftest import bearer, create_account
from tests.helpers import CHAT_MODEL, OPENROUTER_URL, USAGE, chat_completion
from tests.items import new_id
from tests.replaceable import (
    answer_with,
    embed_by_text,
    goes,
    judge_with,
    names_of,
    save,
    save_kitchen,
)
from tests.vectors import keyed_account

pytestmark = pytest.mark.anyio

PATH = "/api/assistant/messages"
TOASTERS = frozenset({"Toaster", "Sandwich grill"})


@pytest.fixture
def judge_route(outbound: respx.MockRouter, embeddings_route: respx.Route) -> respx.Route:
    """The judge's route, with the embeddings that give each function its vector."""
    embeddings_route.mock(side_effect=embed_by_text)
    return outbound.post(OPENROUTER_URL, name="judge")


@pytest.fixture
def use_model(app: FastAPI) -> Callable[[BaseChatModel], None]:
    """Give the app a model of the test's, and no knowledge-base store."""
    app.dependency_overrides[get_knowledge_store] = lambda: None

    def use(model: BaseChatModel) -> None:
        app.dependency_overrides[get_chat_model] = lambda: as_chat_model(model)

    return use


async def context_of(db_connection: AsyncConnection, token: str, settings: Settings) -> ToolContext:
    """The tools' context of the sign-in's account."""
    account = await keyed_account(db_connection, token)
    embeddings = OpenRouterEmbeddings(httpx.AsyncClient(), settings)
    return make_context(db_connection, account, embeddings, settings=settings)


async def call(context: ToolContext, tool: str, **arguments: Any) -> dict[str, Any]:
    """Call a tool as the agent does, and read its JSON result."""
    tools = {built.name: built for built in build_tools(context)}
    return json.loads(await tools[tool].ainvoke(arguments))


def by_name(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {item["name"]: item for item in items}


async def test_the_tool_returns_the_groups_by_handle_and_notes_them_for_the_answer(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
) -> None:
    token = await create_account(api)
    await save(api, token, "Electric kettle", "boils water", mark="loved")
    await save(api, token, "Stovetop kettle", "heats water on a hob")
    await save(api, token, "Thermos", "keeps water hot")
    judge_route.mock(side_effect=judge_with(goes("Electric kettle", "Stovetop kettle")))
    context = await context_of(db_connection, token, make_settings())

    result = await call(context, "find_replaceable")

    [group] = result.pop("groups")
    assert result == {"moreGroups": 0, "pairsCompared": 2, "pairsWaiting": 0}
    assert group["job"] == "Heating water"
    # The loved kettle never goes, and the tool says that it is loved.
    assert by_name(group["items"]) == {
        "Electric kettle": {
            "id": handle(1),
            "name": "Electric kettle",
            "only": "Only the electric kettle",
            "couldGo": False,
            "mark": "loved",
        },
        "Stovetop kettle": {
            "id": handle(2),
            "name": "Stovetop kettle",
            "only": "Only the stovetop kettle",
            "couldGo": True,
        },
    }
    trace = context.trace
    assert isinstance(trace.replaceable, Found)
    assert len(trace.replaceable.groups) == 1
    assert [(billed.kind, billed.error_code) for billed in trace.billed] == [("decluttering", None)]
    assert trace.billed[0].usage.total_tokens == USAGE["total_tokens"]
    [noted] = trace.calls
    assert (noted.name, noted.status, noted.summary) == ("find_replaceable", "ok", "1 group")
    # The handles of the groups' items are the turn's: update_item and a citation may name them.
    assert sorted(trace.numbers) == [1, 2]


async def test_the_tool_runs_once_a_turn(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
) -> None:
    token = await create_account(api)
    await save_kitchen(api, token)
    judge_route.mock(side_effect=judge_with(goes()))
    context = await context_of(db_connection, token, make_settings())
    await call(context, "find_replaceable")

    again = await call(context, "find_replaceable")

    assert again == {"error": "The search already ran in this turn. Answer from its result."}
    assert judge_route.call_count == 1


async def test_the_tool_searches_around_the_items_that_a_tool_returned(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
) -> None:
    token = await create_account(api)
    await save_kitchen(api, token)
    judge_route.mock(side_effect=judge_with(goes("Sandwich grill")))
    context = await context_of(db_connection, token, make_settings())

    unknown = await call(context, "find_replaceable", items=[handle(4)])
    empty = await call(context, "find_replaceable", items=[])

    assert unknown["error"].startswith("No item of this turn has this ID.")
    assert empty == {"error": "items must hold an ID, or be left out for the whole catalog."}
    assert judge_route.call_count == 0

    listed = await call(context, "list_catalog")
    toaster = by_name(listed["items"])["Toaster"]["id"]
    result = await call(context, "find_replaceable", items=[toaster])

    assert names_of(judge_route.calls.last.request) == [TOASTERS]
    assert [sorted(by_name(group["items"])) for group in result["groups"]] == [
        ["Sandwich grill", "Toaster"]
    ]
    assert (result["pairsCompared"], result["inQuestion"]) == (1, [])


async def test_the_tool_says_which_of_the_items_it_was_asked_about_are_in_question(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
) -> None:
    token = await create_account(api)
    await save(api, token, "Toaster", "toasts bread", mark="in_question")
    await save(api, token, "Sandwich grill", "grills sandwiches")
    context = await context_of(db_connection, token, make_settings())
    await call(context, "list_catalog")

    result = await call(context, "find_replaceable", items=[handle(1)])

    assert judge_route.call_count == 0
    assert result == {
        "groups": [],
        "moreGroups": 0,
        "pairsCompared": 0,
        "pairsWaiting": 0,
        "inQuestion": [{"id": handle(1), "name": "Toaster"}],
    }


async def test_a_failed_comparison_is_an_error_result_with_what_it_billed(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
) -> None:
    token = await create_account(api)
    await save_kitchen(api, token)
    judge_route.respond(json=chat_completion("not JSON"))
    context = await context_of(db_connection, token, make_settings())

    result = await call(context, "find_replaceable")

    assert result == {
        "error": "The comparison failed: invalid_model_output. Nothing was compared: the user "
        "can ask again."
    }
    trace = context.trace
    assert trace.replaceable is None
    assert trace.billed == [Billed("decluttering", trace.billed[0].usage, "invalid_model_output")]
    assert (trace.calls[0].name, trace.calls[0].status) == ("find_replaceable", "error")


def slow_judge(seconds: float) -> Callable[[httpx.Request], Any]:
    """A judge that takes `seconds` for a call, and by which the stovetop kettle could go."""

    async def answer(request: httpx.Request) -> httpx.Response:
        await anyio.sleep(seconds)
        return answer_with(request, goes("Stovetop kettle"))

    return answer


async def test_the_run_streams_the_progress_and_the_search_does_not_count_against_its_time(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(agent_module, "RUN_TIMEOUT_SECONDS", 0.3)
    token = await create_account(api)
    await save_kitchen(api, token)
    judge_route.mock(side_effect=slow_judge(0.6))
    settings = make_settings()
    context = await context_of(db_connection, token, settings)
    model = scripted(tool_calls(("find_replaceable", {})), reply("One group of kettles."))

    events = [
        event
        async for event in stream_assistant(
            as_chat_model(model), settings, context, [HumanMessage("What could I let go of?")]
        )
    ]

    assert [type(event) for event in events] == [Progress, Progress, ToolCall, Answer]
    assert events[:2] == [Progress(4, 0, 45), Progress(4, 4, 0)]
    assert isinstance(events[2], ToolCall)
    assert (events[2].name, events[2].summary) == ("find_replaceable", "1 group")
    # The model read the groups as the tool's result.
    result = model.calls[1][-1]
    assert isinstance(result, ToolMessage)
    assert [group["job"] for group in json.loads(str(result.content))["groups"]] == [
        "Heating water"
    ]


async def test_the_runs_own_time_still_ends_it_after_a_search(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(agent_module, "RUN_TIMEOUT_SECONDS", 0.3)
    token = await create_account(api)
    await save_kitchen(api, token)
    judge_route.mock(side_effect=slow_judge(0.4))
    settings = make_settings()
    context = await context_of(db_connection, token, settings)

    def ready(messages: list[BaseMessage]) -> bool:
        # The call after the search never answers.
        return not any(isinstance(message, ToolMessage) for message in messages)

    model = PacedChatModel(
        messages=iter([tool_calls(("find_replaceable", {})), reply("Never sent.")]), ready=ready
    )
    started = time.monotonic()

    with pytest.raises(ApiError) as failure:
        async for _ in stream_assistant(
            as_chat_model(model), settings, context, [HumanMessage("Declutter")]
        ):
            pass

    # The search's time is given back as its call ends: the run has its own 0.3 seconds, not
    # the search's limit besides.
    assert failure.value.code == "provider_timeout"
    assert "0.3 seconds" in failure.value.message
    assert time.monotonic() - started < 3
    assert model.cancelled_calls == 1


async def test_a_search_that_outlasts_its_own_limit_returns_what_it_judged(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(search_module, "SEARCH_TIMEOUT_SECONDS", 0.2)
    monkeypatch.setattr(agent_module, "SEARCH_TIMEOUT_SECONDS", 0.2)
    token = await create_account(api)
    await save_kitchen(api, token)
    judge_route.mock(side_effect=slow_judge(5))
    settings = make_settings()
    context = await context_of(db_connection, token, settings)
    model = scripted(tool_calls(("find_replaceable", {})), reply("Nothing yet."))

    events = [
        event
        async for event in stream_assistant(
            as_chat_model(model), settings, context, [HumanMessage("Declutter")]
        )
    ]

    assert isinstance(events[-1], Answer)
    result = json.loads(str(model.calls[1][-1].content))
    assert (result["groups"], result["pairsCompared"], result["pairsWaiting"]) == ([], 0, 4)


def stream_events(response: httpx.Response) -> list[dict[str, Any]]:
    assert response.status_code == 200
    return [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]


async def ask(api: httpx.AsyncClient, token: str, text: str) -> list[dict[str, Any]]:
    """Send a message, and return the events of the run's stream."""
    response = await api.post(PATH, json={"id": new_id(), "text": text}, headers=bearer(token))
    return stream_events(response)


async def test_the_answer_carries_the_groups_and_the_stream_the_progress(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    use_model: Callable[[BaseChatModel], None],
    judge_route: respx.Route,
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    things = await save_kitchen(api, token)
    judge_route.mock(side_effect=judge_with(goes("Stovetop kettle")))
    use_model(scripted(tool_calls(("find_replaceable", {})), reply("I found one group.")))

    with caplog.at_level(logging.INFO):
        events = await ask(api, token, "What could I let go of?")

    assert [event["type"] for event in events] == ["progress", "progress", "step", "answer"]
    assert events[:2] == [
        {"type": "progress", "pairsTotal": 4, "pairsCompared": 0, "secondsLeft": 45},
        {"type": "progress", "pairsTotal": 4, "pairsCompared": 4, "secondsLeft": 0},
    ]
    assert events[2]["toolCall"]["name"] == "find_replaceable"
    answer = events[3]["answer"]
    assert answer["reply"] == "I found one group."
    found = answer["replaceable"]
    [group] = found.pop("groups")
    assert found == {"moreGroups": 0, "pairsCompared": 4, "pairsWaiting": 0}
    assert group["job"] == "Heating water"
    assert by_name(group["items"]) == {
        "Electric kettle": {
            "id": str(things["Electric kettle"]),
            "name": "Electric kettle",
            "only": "Only the electric kettle",
            "canGo": False,
        },
        "Stovetop kettle": {
            "id": str(things["Stovetop kettle"]),
            "name": "Stovetop kettle",
            "only": "Only the stovetop kettle",
            "canGo": True,
        },
    }
    # The model cited no item: the groups are the tool's, not the reply's.
    assert answer["items"] == []
    billed = await db_connection.execute(
        select(UsageRecord.kind, UsageRecord.model, UsageRecord.error_code).order_by(UsageRecord.id)
    )
    assert ("decluttering", CHAT_MODEL, None) in [tuple(row) for row in billed]
    [line] = [
        json.loads(record.getMessage().removeprefix("request "))
        for record in caplog.records
        if record.name == "app.main" and '"POST", "path": "/api/assistant' in record.getMessage()
    ]
    assert {
        key: line[key] for key in line if "pair" in key or "group" in key or "judge" in key
    } == {
        "replaceable_group_count": 1,
        "pairs_judged": 4,
        "pairs_known": 0,
        "pairs_waiting": 0,
        "failed_judge_calls": 0,
    }
    for text in ("kettle", "Heating water", "let go"):
        assert text not in caplog.text


async def test_the_groups_are_stored_with_the_exchange_and_replayed_as_text(
    api: httpx.AsyncClient,
    use_model: Callable[[BaseChatModel], None],
    judge_route: respx.Route,
) -> None:
    token = await create_account(api)
    await save_kitchen(api, token)
    judge_route.mock(side_effect=judge_with(goes("Stovetop kettle")))
    model = scripted(
        tool_calls(("find_replaceable", {})),
        reply("I found one group."),
        reply("The stovetop kettle, because the electric one does its job."),
    )
    use_model(model)
    first = (await ask(api, token, "What could I let go of?"))[-1]["answer"]

    stored = (await api.get(PATH, headers=bearer(token))).json()["messages"]
    await ask(api, token, "Which kettle?")

    assert stored[0]["answer"]["replaceable"] == first["replaceable"]
    history = model.calls[2]
    assert isinstance(history[2], AIMessage)
    lines = str(history[2].content).split("\n")
    assert lines[:3] == [
        "I found one group.",
        "",
        "The app showed these groups of things that could replace each other:",
    ]
    # Each item with its handle, which a later turn may cite
    electric = f"Electric kettle ({handle(1)}; Only the electric kettle)"
    stovetop = f"Stovetop kettle ({handle(2)}; could go; Only the stovetop kettle)"
    assert lines[3] in (
        f"- Heating water: {electric}, {stovetop}",
        f"- Heating water: {stovetop}, {electric}",
    )
    # A stored search costs nothing again: the second run called no judge.
    assert judge_route.call_count == 1


async def test_an_answer_without_a_search_has_no_groups(
    api: httpx.AsyncClient, use_model: Callable[[BaseChatModel], None]
) -> None:
    token = await create_account(api)
    use_model(scripted(reply("Hello.")))

    events = await ask(api, token, "Hi")

    assert events[-1]["answer"]["replaceable"] is None
