import asyncio
import uuid
from collections.abc import AsyncIterable, AsyncIterator
from contextlib import aclosing
from dataclasses import dataclass, field
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.sse import EventSourceResponse
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from app.assistant.agent import Answer, stream_assistant
from app.assistant.schemas import (
    AssistantAnswerEvent,
    AssistantErrorEvent,
    AssistantEvent,
    AssistantRequest,
    AssistantResponse,
    AssistantStepEvent,
    CitedItem,
    Source,
    ToolCall,
)
from app.assistant.tools import ToolContext, Trace, record_billed, sum_usage
from app.assistant.weather import WeatherClient
from app.db import SessionmakerDep
from app.dependencies import (
    CurrentAccount,
    HttpClientDep,
    SettingsDep,
    UsageRecorder,
    require_client_header,
)
from app.errors import ApiError, ErrorCode, ErrorDetail, error_responses
from app.knowledge.store import KnowledgeStoreDep
from app.llm.chat import ChatModelDep
from app.llm.embeddings import EmbeddingsDep
from app.llm.tracing import TracingDep
from app.responses import ascii_event

router = APIRouter()


@dataclass
class AssistantRun:
    """A request's run, as its usage records need it: the trace, and the error code of a run
    that failed."""

    trace: Trace = field(default_factory=Trace)
    error_code: ErrorCode | None = None


async def assistant_run(record_usage: UsageRecorder) -> AsyncIterator[AssistantRun]:
    """The request's run, whose billed calls are recorded once the response has ended, however it
    ended. The route's generator cannot record them: when the client leaves, FastAPI cancels it,
    at a yield too, and a generator stopped at a yield is closed only after the request, when its
    database session is gone."""
    run = AssistantRun()
    try:
        yield run
    finally:
        await record_billed(record_usage, run.trace, run.error_code)


AssistantRunDep = Annotated[AssistantRun, Depends(assistant_run)]


@router.post(
    "/api/assistant/messages",
    response_class=EventSourceResponse,
    responses=error_responses("invalid_request", "unauthorized", "forbidden", "not_configured"),
    dependencies=[Depends(require_client_header)],
)
async def send_messages(
    body: AssistantRequest,
    request: Request,
    account: CurrentAccount,
    settings: SettingsDep,
    model: ChatModelDep,
    embeddings: EmbeddingsDep,
    store: KnowledgeStoreDep,
    http_client: HttpClientDep,
    sessionmaker: SessionmakerDep,
    tracing: TracingDep,
    run: AssistantRunDep,
) -> AsyncIterable[AssistantEvent]:
    """Ask the assistant, with the conversation so far, and follow its run as server-sent events.

    Each event's data is a JSON object with its `type`: a `step` for each tool call once it has
    ended, then one last event, the `answer`, or an `error` with the API's error body and the
    code `call_limit_exceeded`, `invalid_model_output`, `provider_error` or `provider_timeout`.
    The response is 200 once the run starts: only a request that fails before it gets an error
    status. A comment line keeps the connection alive every 15 seconds.

    The assistant answers from the account's catalog and the knowledge base, through its tools,
    and cites the items and the chunks it draws on. A tool's failure is not an error of the
    request: the reply reports it. Each model call and each embedding that the provider billed
    counts in `GET /api/usage`, in a failed run too, and so does each one that ended before the
    client left, which cancels the run.

    For what to wear, the weather tool reads the forecast at `location`, the person's own, when
    the question names no place, and `today` lets the assistant resolve "tomorrow". Nothing
    stores or logs the location. Without one, when the question names no place, the reply asks
    for it and `needsLocation` is true.

    A request to declutter a part of the catalog, such as a category, gets that part in `items`
    and `offersDecluttering` true: the app then offers a run of `POST /api/decluttering/analysis`
    on their IDs.

    A request to see, change or delete an item gets the item in `openItemId`, and the app opens
    its card. A change to the item's name, category, colors, price, upkeep or usage frequency is
    written at once, by the tool `update_item`, which `toolCalls` shows: the app then reads the
    catalog again. Nothing deletes an item on the assistant's behalf: the card does, after a
    confirmation.
    """
    # FastAPI documents each event's data by the annotation, and sends a ServerSentEvent as it
    # is: ascii_event() writes the JSON, which pydantic's could not for a lone surrogate.
    log: dict[str, object] = request.state.log_fields
    log["message_count"] = len(body.messages)
    trace = run.trace
    context = ToolContext(
        sessionmaker,
        account.id,
        embeddings,
        store,
        trace,
        WeatherClient(http_client),
        location=body.location,
    )
    messages: list[BaseMessage] = [
        HumanMessage(message.content) if message.role == "user" else AIMessage(message.content)
        for message in body.messages
    ]
    answer = None
    try:
        events = stream_assistant(
            model,
            settings,
            context,
            messages,
            # The trace's ID is the request's, the one in X-Request-ID and the request log.
            tracer=None if tracing is None else tracing.tracer(),
            run_id=uuid.UUID(request.state.request_id),
            today=body.today,
        )
        async with aclosing(events):
            async for event in events:
                if isinstance(event, Answer):
                    answer = event
                else:
                    step = ToolCall.model_validate(event, from_attributes=True)
                    yield ascii_event(AssistantStepEvent(type="step", tool_call=step))
    except ApiError as error:
        run.error_code = error.code
        log["error_code"] = error.code
        _log_run(log, trace)
        failure = AssistantErrorEvent(
            type="error",
            error=ErrorDetail(code=error.code, message=error.message, details=error.details),
            usage=sum_usage(trace, settings.chat_model),
        )
        yield ascii_event(failure)
        return
    except asyncio.CancelledError:
        # The client left, or the server is stopping.
        _log_run(log, trace)
        log["cancelled"] = True
        raise
    assert answer is not None, "The run ended without its answer"
    _log_run(log, trace)
    log["reply_length"] = len(answer.reply)
    log["asked_question"] = answer.question is not None
    log["dropped_item_ids"] = answer.dropped_item_ids
    log["dropped_chunk_ids"] = answer.dropped_chunk_ids
    log["needs_location"] = trace.needs_location
    log["offers_decluttering"] = answer.offers_decluttering
    log["offers_before_you_buy"] = answer.purchase is not None
    log["opens_item"] = answer.open_item is not None
    response = AssistantResponse(
        reply=answer.reply,
        question=answer.question,
        items=[CitedItem(id=item_id, name=trace.items[item_id]) for item_id in answer.item_ids],
        sources=[
            Source.model_validate(trace.chunks[chunk_id], from_attributes=True)
            for chunk_id in answer.chunk_ids
        ],
        tool_calls=[ToolCall.model_validate(call, from_attributes=True) for call in trace.calls],
        usage=sum_usage(trace, settings.chat_model),
        needs_location=trace.needs_location,
        offers_decluttering=answer.offers_decluttering,
        purchase=answer.purchase,
        open_item_id=answer.open_item,
    )
    yield ascii_event(AssistantAnswerEvent(type="answer", answer=response))


def _log_run(log: dict[str, object], trace: Trace) -> None:
    log["model_call_count"] = trace.model_calls
    log["tool_call_count"] = len(trace.calls)
