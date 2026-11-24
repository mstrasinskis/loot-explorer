"""The assistant's agent: LangChain's tool-calling agent on the chat model, with the tools, the
call limits, and the grounding check of its structured reply."""

import asyncio
import math
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

import httpx
from anyio import CancelScope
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
from openrouter.errors import OpenRouterError
from pydantic import BaseModel, Field

from app.assistant.prompt import ASSISTANT_TUNINGS, PersonNote, system_prompt
from app.assistant.tools import Billed, ToolCall, ToolContext, Trace, build_tools
from app.before_you_buy.thing import BeforeYouBuyThing
from app.catalog.fields import (
    CATEGORIES,
    COLORS,
    DEFAULT_CATEGORY,
    MAX_COLORS,
    MAX_NAME_LENGTH,
    MAX_NOTE_LENGTH,
    MAX_NOTES_PER_ITEM,
)
from app.catalog.handles import parse_handle
from app.config import Settings
from app.decluttering.search import SEARCH_TIMEOUT_SECONDS, Progress
from app.errors import ApiError
from app.llm.chat import MODEL_CALL_TIMEOUT_SECONDS, ChatModel, build_chat_model, message_usage
from app.llm.openrouter import upstream_error_message
from app.llm.tuning import tuned_for
from app.usage.service import UsageKind

MODEL_CALL_LIMIT = 6
TOOL_CALL_LIMIT = 10
RUN_TIMEOUT_SECONDS = 90
# The name of a run's root in a trace
RUN_NAME = "assistant"
# The tool whose call has a time limit of its own (app/decluttering/search.py)
SEARCH_TOOL = "find_replaceable"


class Purchase(BaseModel):
    """A thing that the user is thinking of buying, as the conversation describes it. Its fields
    are plain text, which `ground()` repairs, so that a slip never costs a model call."""

    name: str = Field(description="What it is, in a few words, such as Black rain jacket")
    category: str = Field(description=f"One of: {', '.join(CATEGORIES)}")
    colors: list[str] = Field(
        default_factory=list,
        description=f"Up to {MAX_COLORS} of: {', '.join(COLORS)}, the dominant first, or none "
        "when the conversation names none",
    )
    notes: list[str] = Field(
        default_factory=list,
        description="What the conversation says about it, one sentence each: what it is, its "
        "details, what it is for and why the user wants it",
    )
    price: float | None = Field(
        default=None, description="Its price in US dollars, when the conversation gives one"
    )


class AssistantReply(BaseModel):
    """The answer. The model gives it by calling a tool of this shape, so it never answers in
    free text. The field descriptions are part of what the model reads."""

    reply: str = Field(description="The answer, in plain text, with no IDs in it")
    item_ids: list[str] = Field(
        default_factory=list,
        description="The IDs of the items that the reply names, such as 23K, copied exactly from "
        "the tool results of this turn or from the items that the conversation named",
    )
    chunk_ids: list[str] = Field(
        default_factory=list,
        description="The IDs of the knowledge-base chunks that the advice comes from, such as "
        "C1, copied exactly from the tool results of this turn",
    )
    question: str | None = Field(
        default=None, description="One clarifying question, when the request is ambiguous"
    )
    purchase: Purchase | None = Field(
        default=None,
        description="The thing, when the user is thinking of buying something: the app then "
        "offers to think the purchase over with them",
    )
    open_item: str | None = Field(
        default=None,
        description="The ID of the one item to open on the screen, such as 23K, when the user "
        "asked to see, open, change or delete an item, copied from a tool result of this turn or "
        "from the items that the conversation named, and cited in item_ids too",
    )


@dataclass
class Answer:
    """The reply after the grounding check: only IDs that the tools returned in this request, or
    the conversation named before it."""

    reply: str
    question: str | None
    item_ids: list[uuid.UUID]
    chunk_ids: list[uuid.UUID]
    # The thing that the reply offers to think over, when the user is thinking of buying it
    purchase: BeforeYouBuyThing | None
    # The item to open on the screen, one of `item_ids`, when the user asked to see, change or
    # delete one
    open_item: uuid.UUID | None
    # What the check dropped, for the request log
    dropped_item_ids: list[str]
    dropped_chunk_ids: list[str]


class UsageMiddleware(AgentMiddleware):
    """Notes each model call in the trace as it returns, with what it billed under `kind`, so
    that a run that fails partway still records its earlier calls."""

    def __init__(self, trace: Trace, model: str, kind: UsageKind = "chat") -> None:
        super().__init__()
        self.trace = trace
        self.model = model
        self.kind = kind

    async def awrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], Awaitable[ModelResponse]],
    ) -> ModelResponse:
        response = await handler(request)
        self.trace.model_calls += 1
        for message in response.result:
            if isinstance(message, AIMessage):
                usage = message_usage(message, self.model)
                if usage is not None:
                    self.trace.billed.append(Billed(self.kind, usage, None))
        return response


async def run_assistant(
    model: ChatModel,
    settings: Settings,
    context: ToolContext,
    messages: list[BaseMessage],
    *,
    tracer: BaseCallbackHandler | None = None,
    run_id: uuid.UUID | None = None,
    today: date | None = None,
    person: Sequence[PersonNote] = (),
    summary: str | None = None,
) -> Answer:
    """Run the agent on the conversation, whose last message is the user's, and return its
    grounded answer. The tools write `context.trace` as they run, and the middleware notes what
    each model call billed under the model's ID, whose tuning gives the system prompt.

    `tracer` gets the run's callbacks: its root run, named `assistant`, with `run_id` as its ID,
    and every model call and tool call under it (docs/adr/0015-langsmith-tracing.md). `today`,
    the date where the user is, goes into the system prompt, for the weather tool's days, and so
    do the notes about the user, `person`, and the summary of the conversation's older
    exchanges, `summary`.

    Raises ApiError: `call_limit_exceeded` when a limit ended the run, `invalid_model_output`
    when the model answered without the reply tool, `provider_timeout` on the run's deadline or
    a model call's, and `provider_error` when a model call failed.
    """
    answer = None
    async for event in stream_assistant(
        model,
        settings,
        context,
        messages,
        tracer=tracer,
        run_id=run_id,
        today=today,
        person=person,
        summary=summary,
    ):
        if isinstance(event, Answer):
            answer = event
    assert answer is not None, "The run ended without its answer"
    return answer


async def stream_assistant(
    model: ChatModel,
    settings: Settings,
    context: ToolContext,
    messages: list[BaseMessage],
    *,
    tracer: BaseCallbackHandler | None = None,
    run_id: uuid.UUID | None = None,
    today: date | None = None,
    person: Sequence[PersonNote] = (),
    summary: str | None = None,
) -> AsyncIterator[ToolCall | Progress | Answer]:
    """Run the agent as `run_assistant()` does, and yield each tool call once it has ended, in
    the order of `context.trace.calls`, the progress of the search for replaceable things while
    it compares, then the grounded answer, last. Raises what `run_assistant()` raises.

    The search has a time limit of its own, SEARCH_TIMEOUT_SECONDS, beside the run's: the time
    it takes does not count against RUN_TIMEOUT_SECONDS."""
    agent = create_agent(
        model.llm,
        tools=build_tools(context),
        system_prompt=system_prompt(model.id, today, person, summary),
        middleware=[
            # Both end the run instead of raising, so that the run's trace stays readable.
            ModelCallLimitMiddleware(run_limit=MODEL_CALL_LIMIT, exit_behavior="end"),
            ToolCallLimitMiddleware(run_limit=TOOL_CALL_LIMIT, exit_behavior="end"),
            UsageMiddleware(context.trace, model.id),
        ],
        # Explicit, so that the scripted model of the tests answers the way the real one does.
        # LangChain would otherwise ask this model's provider for JSON output on the last turn.
        response_format=ToolStrategy(AssistantReply),
    )
    config: RunnableConfig = {"run_name": RUN_NAME, "callbacks": [tracer] if tracer else []}
    if run_id is not None:
        config["run_id"] = run_id
    # "updates" streams each task of the graph as it ends, a tool call among them, "values" the
    # state after each step, of which the last is the run's result, and "custom" what a tool
    # writes while it runs, the progress of the search for replaceable things.
    chunks = agent.astream(
        {"messages": messages}, config, stream_mode=["updates", "values", "custom"]
    )
    # A task of its own reads the chunks. With "custom", LangGraph runs each model call and each
    # tool in a task that only the stream's cleanup cancels, and that cleanup does not survive a
    # second cancellation. A response whose client left is cancelled through an anyio scope,
    # again at every wait, and the call that was running would go on, unbilled. The task is
    # outside that scope, so the `finally` below cancels it once and waits for the cleanup.
    queue: asyncio.Queue[tuple[str, Any] | Exception | None] = asyncio.Queue()
    reader = asyncio.create_task(_read_chunks(chunks, queue))
    # One deadline for the whole run, applied to each wait for the next chunk. A timeout around
    # the loop would span the yields, and its cancellation could land in the caller's code.
    allowed: float = RUN_TIMEOUT_SECONDS
    started = asyncio.get_running_loop().time()
    searching = False
    state: dict[str, Any] = {}
    yielded = 0
    try:
        while (chunk := await _next_chunk(queue, started, allowed, settings)) is not None:
            mode, data = chunk
            if mode == "values":
                state = data
            elif mode == "custom" and isinstance(data, Progress):
                if not searching:
                    # The search's own limit, until its call ends and says what it took
                    searching = True
                    allowed += SEARCH_TIMEOUT_SECONDS
                yield data
            # Each tool records its call as it ends, before its task's update arrives.
            for call in context.trace.calls[yielded:]:
                yielded += 1
                if searching and call.name == SEARCH_TOOL:
                    searching = False
                    allowed -= max(0.0, SEARCH_TIMEOUT_SECONDS - call.duration_ms / 1000)
                yield call
    finally:
        reader.cancel()
        with CancelScope(shield=True):
            await asyncio.wait([reader])
    reply = state.get("structured_response")
    if reply is None:
        raise _no_reply_error(state["messages"], context.trace.model_calls)
    yield ground(reply, context.trace)


async def _read_chunks(
    chunks: AsyncIterator[tuple[str, Any]],
    queue: asyncio.Queue[tuple[str, Any] | Exception | None],
) -> None:
    """Put the run's chunks into `queue` as they come, then None, or the exception that ended
    the run."""
    try:
        async for chunk in chunks:
            queue.put_nowait(chunk)
    except Exception as error:
        queue.put_nowait(error)
    else:
        queue.put_nowait(None)


async def _next_chunk(
    queue: asyncio.Queue[tuple[str, Any] | Exception | None],
    started: float,
    allowed: float,
    settings: Settings,
) -> tuple[str, Any] | None:
    """The run's next chunk, or None once the run has ended. Raises a model call's failure, or
    the run's deadline, `allowed` seconds from `started`, as an ApiError."""
    try:
        async with asyncio.timeout_at(started + allowed):
            chunk = await queue.get()
    except TimeoutError:
        # The run's own limit: `allowed` holds the time of a search besides.
        raise ApiError(
            "provider_timeout",
            f"The assistant did not answer within {RUN_TIMEOUT_SECONDS:g} seconds.",
        ) from None
    if not isinstance(chunk, Exception):
        return chunk
    try:
        raise chunk
    except httpx.TimeoutException:
        raise ApiError("provider_timeout", "OpenRouter did not answer in time.") from None
    except OpenRouterError as error:
        raise ApiError(
            "provider_error", upstream_error_message(error.raw_response, settings)
        ) from error
    except httpx.HTTPError as error:
        raise ApiError(
            "provider_error", f"OpenRouter request failed: {type(error).__name__}"
        ) from error


def build_assistant_model(
    http_client: httpx.AsyncClient,
    settings: Settings,
    model: str,
    *,
    timeout_seconds: float = MODEL_CALL_TIMEOUT_SECONDS,
) -> ChatModel:
    """`model` at the reasoning effort of the assistant's tuning for it. Raises ApiError
    without a key."""
    tuning = tuned_for(ASSISTANT_TUNINGS, model)
    llm = build_chat_model(
        http_client,
        settings,
        model,
        reasoning_effort=tuning.reasoning_effort,
        timeout_seconds=timeout_seconds,
    )
    return ChatModel(model, llm)


def _no_reply_error(messages: list[BaseMessage], model_calls: int) -> ApiError:
    """Why the run ended without a reply: a limit ended it, or the model answered without the
    reply tool, which `tool_choice` forbids. The run's messages hold every tool call the model
    asked for, the blocked ones included."""
    requested = sum(
        len(message.tool_calls) for message in messages if isinstance(message, AIMessage)
    )
    if model_calls >= MODEL_CALL_LIMIT or requested > TOOL_CALL_LIMIT:
        return ApiError(
            "call_limit_exceeded", "The assistant reached its call limit without answering."
        )
    return ApiError("invalid_model_output", "The model answered without the reply tool.")


def ground(reply: AssistantReply, trace: Trace) -> Answer:
    """Keep only the items whose handles a tool returned in this request or the conversation
    named before it, and the chunks whose handles the knowledge-base search of this request
    returned. A handle whose letter does not fit its digits, and a text that is no handle, are
    dropped too. The thing of
    a purchase stands only with a name, and the item to open only when it is such an item, cited
    with the others."""
    citable = trace.citable()
    item_ids, dropped_items = known_items(reply.item_ids, citable)
    opened, dropped_open = known_items([reply.open_item] if reply.open_item else [], citable)
    open_item = opened[0] if opened else None
    if open_item is not None and open_item not in item_ids:
        item_ids.append(open_item)
    chunk_ids, dropped_chunks = known_chunks(reply.chunk_ids, trace.chunk_handles)
    return Answer(
        reply=reply.reply,
        question=reply.question,
        item_ids=item_ids,
        chunk_ids=chunk_ids,
        purchase=None if reply.purchase is None else purchase_thing(reply.purchase),
        open_item=open_item,
        dropped_item_ids=dropped_items + dropped_open,
        dropped_chunk_ids=dropped_chunks,
    )


def purchase_thing(purchase: Purchase) -> BeforeYouBuyThing | None:
    """The thing as `POST /api/before-you-buy/sessions` takes it, repaired as the recognition output
    is: its text on one line, trimmed and clipped, blank and repeated notes left out, an unknown
    category `other`, unknown and repeated colors left out, and a price that is not a finite
    number of zero or more unknown. None when it has no name."""
    name = _clean(purchase.name, MAX_NAME_LENGTH)
    if not name:
        return None
    notes = (_clean(note, MAX_NOTE_LENGTH) for note in purchase.notes)
    category = purchase.category.strip().lower()
    colors = (color.strip().lower() for color in purchase.colors)
    price = purchase.price
    return BeforeYouBuyThing(
        name=name,
        notes=list(dict.fromkeys(note for note in notes if note))[:MAX_NOTES_PER_ITEM],
        category=category if category in CATEGORIES else DEFAULT_CATEGORY,
        colors=list(dict.fromkeys(color for color in colors if color in COLORS))[:MAX_COLORS],
        purchase_price=price if price is not None and math.isfinite(price) and price >= 0 else None,
    )


def _clean(text: str, max_length: int) -> str:
    """Model text on one line, trimmed and clipped, without a NUL character or an unpaired
    surrogate, which the session's start would refuse."""
    storable = text.replace("\x00", "").encode(errors="replace").decode()
    return " ".join(storable.split())[:max_length]


def known_items(
    cited: list[str], numbers: Mapping[int, uuid.UUID]
) -> tuple[list[uuid.UUID], list[str]]:
    """The items whose handles `cited` holds, once each and in order, and the rest: a text
    that is no handle or that fails its check letter, and a handle that no tool returned."""
    kept: list[uuid.UUID] = []
    dropped: list[str] = []
    for text in cited:
        number = parse_handle(text)
        item_id = None if number is None else numbers.get(number)
        if item_id is None:
            # Clipped to a UUID's length, because it is model output.
            dropped.append(text[:36])
        elif item_id not in kept:
            kept.append(item_id)
    return kept, dropped


def known_chunks(
    cited: list[str], handles: Mapping[str, uuid.UUID]
) -> tuple[list[uuid.UUID], list[str]]:
    """The chunks whose handles `cited` holds, once each and in order, and the rest: a handle
    that no search of the request returned."""
    kept: list[uuid.UUID] = []
    dropped: list[str] = []
    for text in cited:
        chunk_id = handles.get(text.strip().upper())
        if chunk_id is None:
            # Clipped to a UUID's length, because it is model output.
            dropped.append(text[:36])
        elif chunk_id not in kept:
            kept.append(chunk_id)
    return kept, dropped
