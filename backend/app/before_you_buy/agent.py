"""The agent of a Before you buy session: LangChain's tool-calling agent on the chat model at the
session's reasoning effort, with three of the assistant's read-only tools, the ones over the catalog
and the knowledge base, the call limits, and the grounding check of its structured turn."""

import asyncio
import json
import re
import uuid
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Annotated, Any

import httpx
from fastapi import Depends, Request
from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ModelRequest,
    ModelResponse,
    ToolCallLimitMiddleware,
)
from langchain.agents.structured_output import ToolStrategy
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool
from openrouter.errors import OpenRouterError
from pydantic import BaseModel, Field

from app.assistant.agent import UsageMiddleware, known_chunks, known_items
from app.assistant.schemas import Source
from app.assistant.tools import ToolContext, Trace, build_tools
from app.auth.dependencies import CurrentAccount
from app.before_you_buy.prompt import BEFORE_YOU_BUY_TUNINGS
from app.before_you_buy.schemas import BeforeYouBuyTurn
from app.config import Settings
from app.dependencies import SettingsDep
from app.disconnect import ClientLeft
from app.errors import ApiError
from app.llm.chat import ChatModel, account_model, build_chat_model
from app.llm.openrouter import upstream_error
from app.llm.tuning import tuned_for

# A turn is one model call, one or two more after the searches, and room for the retries of the
# structured output. The searches are few: the knowledge base, and an item now and then.
MODEL_CALL_LIMIT = 5
TOOL_CALL_LIMIT = 8
# Each phase of a model call, and the whole turn
MODEL_CALL_TIMEOUT_SECONDS = 60
TURN_TIMEOUT_SECONDS = 120
# The name of a turn's root in a trace
RUN_NAME = "before_you_buy"
# What the person says to open the session: the agent's first turn names what they own like it.
OPENING = "I'm thinking of buying this."
# The assistant's tools that the agent gets: the ones that read the catalog and the knowledge base
TOOL_NAMES = ("search_catalog", "list_catalog", "search_knowledge_base")
# A reply whose last sentence is a question: it ends in a question mark, the full-width one
# (U+FF1F) and the Arabic one (U+061F) too, with only quotes, brackets and spaces after it.
_ENDS_IN_QUESTION = re.compile("[?\uff1f\u061f][\\s\"'\u201d\u2019\u00bb)\\]]*$")


class Turn(BaseModel):
    """A turn of the session. The model gives it by calling a tool of this shape, after its
    searches, so it never answers in free text. The field descriptions are part of what the
    model reads."""

    reply: str = Field(description="The answer, in plain text, with no IDs in it")
    item_ids: list[str] = Field(
        default_factory=list,
        description="The IDs of the person's items that the reply names, such as 23K, copied "
        "exactly as the prompt or a tool result gives them",
    )
    chunk_ids: list[str] = Field(
        default_factory=list,
        description="The IDs of the knowledge-base chunks that the reply draws on, such as C1, "
        "copied exactly from the tool results of this turn",
    )
    question: str | None = Field(default=None, description="One question for the person, or null")


@dataclass
class TurnResult:
    """A turn that ran: the turn as the API returns it, and what the grounding check dropped,
    for the log."""

    turn: BeforeYouBuyTurn
    dropped_item_ids: list[str]
    dropped_chunk_ids: list[str]
    dropped_question: bool = False


def ground(turn: Turn, trace: Trace) -> TurnResult:
    """Keep only the items whose handles the agent was shown, which `trace.numbers` holds: the
    prompt's, the earlier turns' and its tools', and the chunks whose handles its searches
    returned, which `trace.chunk_handles` holds. A text that is no handle, or whose check letter
    does not fit its digits, is dropped too.

    The question is dropped when the reply ends in a question itself: the session shows the
    question under the reply, and some models ask in both, which would show it twice."""
    item_ids, dropped_items = known_items(turn.item_ids, trace.numbers)
    chunk_ids, dropped_chunks = known_chunks(turn.chunk_ids, trace.chunk_handles)
    sources = [
        Source.model_validate(trace.chunks[chunk_id], from_attributes=True)
        for chunk_id in chunk_ids
    ]
    asked_twice = turn.question is not None and bool(_ENDS_IN_QUESTION.search(turn.reply))
    result = BeforeYouBuyTurn(
        reply=turn.reply,
        item_ids=item_ids,
        sources=sources,
        question=None if asked_twice else turn.question,
    )
    return TurnResult(result, dropped_items, dropped_chunks, asked_twice)


def turn_message(turn: BeforeYouBuyTurn, handles: Mapping[uuid.UUID, str]) -> AIMessage:
    """A turn as the agent's message in the history of a later turn: the turn tool's fields,
    with the items by their handles, `handles`. An item that the catalog no longer holds keeps its
    ID, which no handle matches. The chunks stay out, because a later turn has not seen them."""
    data = {
        "reply": turn.reply,
        "item_ids": [handles.get(item_id, str(item_id)) for item_id in turn.item_ids],
        "question": turn.question,
    }
    return AIMessage(json.dumps(data))


async def run_turn(
    model: ChatModel,
    settings: Settings,
    prompt: str,
    history: list[BaseMessage],
    context: ToolContext,
    *,
    tracer: BaseCallbackHandler | None = None,
    run_id: uuid.UUID | None = None,
    client_left: asyncio.Event | None = None,
) -> TurnResult:
    """One turn of the agent with the system prompt `prompt`, on the conversation `history`,
    whose last message is the person's. The tools read through `context`, whose trace holds the
    items that the agent was shown before the run, and the middleware notes what each model call
    billed in it, under the kind `before_you_buy` and the model's ID. Once `client_left` is set,
    the turn makes no more model calls, and raises ClientLeft: the call under way ends, so that
    what it billed is noted.

    `tracer` gets the turn's callbacks: its root run, named `before_you_buy`, with `run_id` as its ID,
    and every model call and tool call under it (docs/adr/0015-langsmith-tracing.md).

    Raises ApiError: `call_limit_exceeded` when a limit ended the run, `invalid_model_output`
    when the model answered without the turn tool, `provider_timeout` on the turn's deadline or
    a model call's, `out_of_credit` when the credit that would pay for a model call is spent, and
    `provider_error` when a model call failed otherwise.
    """
    tools = [tool for tool in build_tools(context) if tool.name in TOOL_NAMES]
    turn = await _run_agent(
        model,
        settings,
        prompt,
        history,
        tools,
        context.trace,
        tracer=tracer,
        run_id=run_id,
        client_left=client_left,
    )
    return ground(turn, context.trace)


class StopWhenClientLeft(AgentMiddleware):
    """Ends the run before a model call once the client has left, with ClientLeft. A call
    under way goes on: a request that the provider has received may be billed anyway, and only
    its answer tells what it billed."""

    def __init__(self, left: asyncio.Event) -> None:
        super().__init__()
        self.left = left

    async def awrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], Awaitable[ModelResponse]],
    ) -> ModelResponse:
        if self.left.is_set():
            raise ClientLeft
        return await handler(request)


async def _run_agent(
    model: ChatModel,
    settings: Settings,
    prompt: str,
    history: list[BaseMessage],
    tools: list[BaseTool],
    trace: Trace,
    *,
    tracer: BaseCallbackHandler | None,
    run_id: uuid.UUID | None,
    client_left: asyncio.Event | None,
) -> Turn:
    """The agent's run, with the limits and the usage middleware, which ends in a turn or an
    ApiError, or in ClientLeft once `client_left` is set."""
    # Any states: create_agent() types every middleware with one state, and each limit has its
    # own.
    middleware: list[AgentMiddleware[Any, Any, Any]] = [
        # Both end the run instead of raising, so that the run's trace stays readable.
        ModelCallLimitMiddleware(run_limit=MODEL_CALL_LIMIT, exit_behavior="end"),
        ToolCallLimitMiddleware(run_limit=TOOL_CALL_LIMIT, exit_behavior="end"),
        UsageMiddleware(trace, model.id, "before_you_buy"),
    ]
    if client_left is not None:
        middleware.append(StopWhenClientLeft(client_left))
    agent = create_agent(
        model.llm,
        tools=tools,
        system_prompt=prompt,
        middleware=middleware,
        # Explicit, so that the scripted model of the tests answers the way the real one does.
        response_format=ToolStrategy(Turn),
    )
    config: RunnableConfig = {"run_name": RUN_NAME, "callbacks": [tracer] if tracer else []}
    if run_id is not None:
        config["run_id"] = run_id
    try:
        async with asyncio.timeout(TURN_TIMEOUT_SECONDS):
            state = await agent.ainvoke({"messages": history}, config)
    except TimeoutError:
        raise ApiError(
            "provider_timeout", f"The agent did not answer within {TURN_TIMEOUT_SECONDS} seconds."
        ) from None
    except httpx.TimeoutException:
        raise ApiError("provider_timeout", "OpenRouter did not answer in time.") from None
    except OpenRouterError as error:
        raise upstream_error(error.raw_response, settings) from error
    except httpx.HTTPError as error:
        raise ApiError(
            "provider_error", f"OpenRouter request failed: {type(error).__name__}"
        ) from error
    turn = state.get("structured_response")
    if turn is None:
        raise _no_turn_error(state["messages"], trace.model_calls)
    return turn


def _no_turn_error(messages: list[BaseMessage], model_calls: int) -> ApiError:
    """Why the run ended without a turn: a limit ended it, or the model answered without the
    turn tool. The run's messages hold every tool call the model asked for, the blocked ones
    included."""
    requested = sum(
        len(message.tool_calls) for message in messages if isinstance(message, AIMessage)
    )
    if model_calls >= MODEL_CALL_LIMIT or requested > TOOL_CALL_LIMIT:
        return ApiError("call_limit_exceeded", "The agent reached its call limit without a turn.")
    return ApiError("invalid_model_output", "The model answered without the turn tool.")


def build_before_you_buy_model(
    http_client: httpx.AsyncClient, settings: Settings, model: str
) -> ChatModel:
    """`model` at the reasoning effort of the sessions' tuning for it, with the timeout of a
    session's model call. Raises ApiError without a key."""
    tuning = tuned_for(BEFORE_YOU_BUY_TUNINGS, model)
    llm = build_chat_model(
        http_client,
        settings,
        model,
        reasoning_effort=tuning.reasoning_effort,
        timeout_seconds=MODEL_CALL_TIMEOUT_SECONDS,
    )
    return ChatModel(model, llm)


def get_before_you_buy_model(
    request: Request, account: CurrentAccount, settings: SettingsDep
) -> ChatModel:
    """The sessions' model of the account's mode, among those that the lifespan in
    `app/main.py` built, which the tests override. Without a key there are none, and the request
    fails with `not_configured`."""
    return account_model(request.app.state.before_you_buy_models, settings, account.chat_mode)


BeforeYouBuyModelDep = Annotated[ChatModel, Depends(get_before_you_buy_model)]
