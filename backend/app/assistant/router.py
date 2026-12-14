import asyncio
import uuid
from collections.abc import AsyncIterable, AsyncIterator
from contextlib import aclosing
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.sse import EventSourceResponse
from langchain_core.messages import HumanMessage
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.agent import Answer, stream_assistant
from app.assistant.history import (
    Exchange,
    NamedItem,
    Summary,
    append_message,
    cited_items,
    clear_history,
    find_message,
    history_messages,
    past_window,
    read_history,
    read_named_items,
    read_summary,
    replayed,
)
from app.assistant.prompt import PersonNote
from app.assistant.schemas import (
    AssistantAnswerEvent,
    AssistantConversation,
    AssistantErrorEvent,
    AssistantEvent,
    AssistantMessage,
    AssistantProgressEvent,
    AssistantRequest,
    AssistantResponse,
    AssistantStepEvent,
    CitedItem,
    Replaceable,
    ReplaceableGroup,
    ReplaceableItem,
    Source,
    ToolCall,
    WeatherWindow,
)
from app.assistant.summary import fold_history
from app.assistant.tools import ToolContext, Trace, record_billed, sum_usage
from app.assistant.weather import WeatherClient
from app.auth.dependencies import CurrentAccount, require_client_header
from app.catalog.handles import numbers_in
from app.catalog.notes import read_notes
from app.catalog.service import list_items
from app.db import SessionDep, SessionmakerDep
from app.decluttering.search import Found, Progress
from app.dependencies import HttpClientDep, SettingsDep, UsageRecorder
from app.errors import ApiError, ErrorCode, ErrorDetail, error_responses
from app.knowledge.store import KnowledgeStoreDep
from app.llm.chat import ChatModelDep
from app.llm.embeddings import EmbeddingsDep
from app.llm.tracing import TracingDep
from app.request_limit import within_request_limit
from app.responses import ascii_event

router = APIRouter()


async def read_person(session: AsyncSession, account_id: uuid.UUID) -> list[PersonNote]:
    """The notes about the person, in their order, each with the name of the item it links to."""
    notes = await read_notes(session, account_id, None)
    linked = [note.related_item_id for note in notes if note.related_item_id is not None]
    names = {item.id: item.name for item in await list_items(session, account_id, linked)}
    return [
        PersonNote(
            note.text, None if note.related_item_id is None else names.get(note.related_item_id)
        )
        for note in notes
    ]


MessageKey = tuple[uuid.UUID, uuid.UUID]


class RunningMessages:
    """The messages whose request is going, by the account and the message's ID, so that a
    message sent again while its run goes on, after a connection that seemed lost, waits for
    that run and gets its stored answer instead of starting a second. It lives in the process,
    which is exact for the one process that the image runs."""

    def __init__(self) -> None:
        self._ends: dict[MessageKey, asyncio.Event] = {}

    async def claim(self, key: MessageKey) -> bool:
        """Wait until no request of the message is going, then hold the message until
        `release()`. Whether it waited."""
        waited = False
        while (end := self._ends.get(key)) is not None:
            waited = True
            await end.wait()
        self._ends[key] = asyncio.Event()
        return waited

    def release(self, key: MessageKey) -> None:
        end = self._ends.pop(key)
        end.set()


def get_running_messages(request: Request) -> RunningMessages:
    """The app's one register, from `create_app()`."""
    return request.app.state.running_messages


RunningMessagesDep = Annotated[RunningMessages, Depends(get_running_messages)]


@dataclass
class AssistantRun:
    """A request's run, as its usage records need it: the trace, and the error code of a run
    that failed, with the message that the request holds once it has claimed it."""

    trace: Trace = field(default_factory=Trace)
    error_code: ErrorCode | None = None
    claimed: MessageKey | None = None


async def assistant_run(
    record_usage: UsageRecorder, running: RunningMessagesDep
) -> AsyncIterator[AssistantRun]:
    """The request's run, whose billed calls are recorded, and whose message is let go, once the
    response has ended, however it ended. The route's generator cannot do either: when the
    client leaves, FastAPI cancels it, at a yield too, and a generator stopped at a yield is
    closed only after the request, when its database session is gone."""
    run = AssistantRun()
    try:
        yield run
    finally:
        if run.claimed is not None:
            running.release(run.claimed)
        await record_billed(record_usage, run.trace, run.error_code)


AssistantRunDep = Annotated[AssistantRun, Depends(assistant_run)]


@router.post(
    "/api/assistant/messages",
    response_class=EventSourceResponse,
    responses=error_responses(
        "invalid_request", "unauthorized", "forbidden", "rate_limited", "not_configured"
    ),
    dependencies=[Depends(require_client_header), Depends(within_request_limit)],
)
async def send_message(
    body: AssistantRequest,
    request: Request,
    account: CurrentAccount,
    settings: SettingsDep,
    model: ChatModelDep,
    embeddings: EmbeddingsDep,
    store: KnowledgeStoreDep,
    http_client: HttpClientDep,
    sessionmaker: SessionmakerDep,
    session: SessionDep,
    tracing: TracingDep,
    run: AssistantRunDep,
    running: RunningMessagesDep,
    record_usage: UsageRecorder,
    background_tasks: BackgroundTasks,
) -> AsyncIterable[AssistantEvent]:
    """Send a message to the assistant, and follow its run as server-sent events.

    The server keeps the conversation: its latest exchanges, which `GET` returns, go before the
    message as the assistant's history, text only, each answer with the items it named by their
    handles, and the exchange joins them once the run has answered, so that a reload shows it and
    the next message follows it. Once the exchanges pass 30, or 40,000 characters, the oldest are
    folded into the summary of the conversation after the response, by a call to the chat model,
    until 20 are left, or 25,000 characters; the summary goes into the assistant's prompt, and so
    do the notes about the person, which `PUT /api/profile` writes. The reply may cite an item
    that the conversation named, and the tools act only on the items that they found in the
    request. A run that fails stores nothing, and an answer that cannot be stored still goes
    out. `id` is the message's, made by the client: a request sent again with the ID of a stored
    message, after its answer was lost on its way, gets that answer as its one event and starts no
    run. Sent again while the message's run still goes on, it waits for that run to end, and
    then gets its answer, or runs once that run has failed or its client has left.

    Each event's data is a JSON object with its `type`: a `step` for each tool call once it has
    ended, a `progress` while the search for replaceable things compares, then one last event,
    the `answer`, or an `error` with the API's error body and the code `call_limit_exceeded`,
    `invalid_model_output`, `provider_error`, `provider_timeout` or `out_of_credit`.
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

    A request to declutter, the whole catalog, a part of it or one item, runs the search for
    the things that could replace each other, the tool `find_replaceable`, and gets its groups in
    `replaceable`, beside the reply: each a job with the items that share it, of which one could
    go. The search compares pairs of items with a model, for up to three minutes beside the
    run's own time, and keeps its verdicts, so that the next search compares only the pairs that
    are new. While it compares, `progress` events carry the pairs to compare, those compared and
    an estimate of the seconds left. The app shows the groups with the buttons that mark an
    item, `PUT /api/items/{id}` with its `mark`.

    A request to see, change or delete an item gets the item in `openItemId`, and the app opens
    its card. A change to the item's name, category, colors, price, upkeep or usage frequency is
    written at once, by the tool `update_item`, which `toolCalls` shows: the app then reads the
    catalog again. Nothing deletes an item on the assistant's behalf: the card does, after a
    confirmation.
    """
    # FastAPI documents each event's data by the annotation, and sends a ServerSentEvent as it
    # is: ascii_event() writes the JSON, which pydantic's could not for a lone surrogate.
    log: dict[str, object] = request.state.log_fields
    # One request of a message at a time: one sent again while its run goes on waits for it,
    # with no transaction open, since the sign-in's has ended.
    key = (account.id, body.id)
    if await running.claim(key):
        log["waited"] = True
    run.claimed = key
    # The conversation so far, with the items it named, and the notes about the person, read and
    # committed before the run, so that no transaction is open during it (ADR-0033). A message
    # answered already is one whose answer was lost on its way: its stored answer goes back, and
    # nothing runs.
    answered = await find_message(session, account.id, body.id)
    history: list[Exchange] = []
    replay: list[Exchange] = []
    summary: Summary | None = None
    named: list[NamedItem] = []
    person: list[PersonNote] = []
    if answered is None:
        history = await read_history(session, account.id)
        replay = replayed(history)
        summary = await read_summary(session, account.id)
        named = await read_named_items(
            session,
            account.id,
            cited_items(exchange.answer for exchange in replay),
            () if summary is None else numbers_in(summary.text),
        )
        person = await read_person(session, account.id)
    await session.commit()
    if answered is not None:
        log["repeated"] = True
        yield ascii_event(_answer_event(answered.answer))
        return
    log["history_count"] = len(replay)
    log["has_summary"] = summary is not None
    log["person_note_count"] = len(person)
    log["model"] = model.id
    trace = run.trace
    context = ToolContext(
        sessionmaker,
        account.id,
        embeddings,
        trace,
        store,
        WeatherClient(http_client),
        http_client,
        settings,
        location=body.location,
        message=body.text,
    )
    handles = {item.id: trace.add_replayed(item.id, item.number, item.name) for item in named}
    messages = [*history_messages(replay, handles), HumanMessage(body.text)]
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
            person=person,
            summary=None if summary is None else summary.text,
        )
        async with aclosing(events):
            async for event in events:
                if isinstance(event, Answer):
                    answer = event
                elif isinstance(event, Progress):
                    yield ascii_event(
                        AssistantProgressEvent(
                            type="progress",
                            pairs_total=event.pairs_total,
                            pairs_compared=event.pairs_compared,
                            seconds_left=event.seconds_left,
                        )
                    )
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
            usage=sum_usage(trace, model.id),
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
    # Counts alone: what the grounding dropped is the model's output, whatever it wrote.
    log["dropped_item_count"] = len(answer.dropped_item_ids)
    log["dropped_chunk_count"] = len(answer.dropped_chunk_ids)
    log["needs_location"] = trace.needs_location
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
        usage=sum_usage(trace, model.id),
        needs_location=trace.needs_location,
        weather=[WeatherWindow.model_validate(window) for window in trace.weather.values()],
        replaceable=None if trace.replaceable is None else _replaceable(trace.replaceable),
        purchase=answer.purchase,
        open_item_id=answer.open_item,
    )
    # Stored before the answer goes out, so that a reload and the next message find it. An
    # exchange that cannot be stored only adds its error to the log line, as a usage record
    # does: the run is paid for, and the answer still goes out.
    try:
        await append_message(session, account.id, body.id, body.text, response, datetime.now(UTC))
        await session.commit()
    except SQLAlchemyError as error:
        await session.rollback()
        log["store_error"] = type(error).__name__
    else:
        # The fold reads the conversation again, after the response, and a model call of its
        # own does not hold the answer back.
        if past_window([*history, Exchange(body.id, body.text, response)]):
            background_tasks.add_task(
                fold_history,
                sessionmaker,
                account.id,
                http_client,
                settings,
                record_usage,
                log,
            )
    yield ascii_event(_answer_event(response))


def _answer_event(answer: AssistantResponse) -> AssistantAnswerEvent:
    return AssistantAnswerEvent(type="answer", answer=answer)


def _replaceable(found: Found) -> Replaceable:
    """What the search found, as the answer carries it, from the tool's own result and not from
    the model's text."""
    return Replaceable(
        groups=[
            ReplaceableGroup(
                job=group.job,
                items=[
                    ReplaceableItem(
                        id=item.item_id,
                        name=found.items[item.item_id].name,
                        only=item.only,
                        can_go=item.can_go,
                    )
                    for item in group.items
                ],
            )
            for group in found.groups
        ],
        more_groups=found.more_groups,
        pairs_compared=found.pairs_judged + found.pairs_known,
        pairs_waiting=found.pairs_waiting,
    )


def _log_run(log: dict[str, object], trace: Trace) -> None:
    log["model_call_count"] = trace.model_calls
    log["tool_call_count"] = len(trace.calls)
    found = trace.replaceable
    if found is not None:
        log["replaceable_group_count"] = len(found.groups) + found.more_groups
        log["pairs_judged"] = found.pairs_judged
        log["pairs_known"] = found.pairs_known
        log["pairs_waiting"] = found.pairs_waiting
        log["failed_judge_calls"] = found.failed_calls


def _message(stored: Exchange) -> AssistantMessage:
    return AssistantMessage(id=stored.id, text=stored.text, answer=stored.answer)


@router.get(
    "/api/assistant/messages",
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def read_conversation(account: CurrentAccount, session: SessionDep) -> AssistantConversation:
    """The conversation so far: the account's latest exchanges, oldest first, each the person's
    message with the answer as the run returned it. The chat shows them after a reload, and a
    message sent now follows them. The summary of the older ones stays on the server."""
    stored = await read_history(session, account.id)
    return AssistantConversation(messages=[_message(row) for row in stored])


@router.delete(
    "/api/assistant/messages",
    status_code=204,
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def clear_conversation(account: CurrentAccount, session: SessionDep) -> None:
    """Delete the conversation, its exchanges and its summary: the chat starts empty, and the next
    message has no history."""
    await clear_history(session, account.id)
    await session.commit()
