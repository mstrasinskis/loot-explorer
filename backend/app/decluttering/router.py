"""The routes of decluttering: the sessions, each on one item that other items could replace,
found and assessed at the start, in which the agent talks the item over with the person, and
the trials, living without an item for a while."""

import asyncio
import uuid
from collections.abc import AsyncIterable, AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Request
from fastapi.sse import EventSourceResponse
from langchain_core.language_models import BaseChatModel
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.assistant.tools import Billed, Trace, record_billed, sum_usage
from app.catalog.content import open_content, open_thumbnail
from app.catalog.fields import MAX_NOTES_PER_ITEM
from app.catalog.notes import NotesFull
from app.catalog.schemas import thumbnail_data_url
from app.catalog.service import mark_edited
from app.crypto import Key
from app.db import SessionDep, SessionmakerDep
from app.decluttering.agent import OPENING, DeclutteringModelDep
from app.decluttering.assessment import assess
from app.decluttering.schemas import (
    DeclutteringErrorEvent,
    DeclutteringMessageInput,
    DeclutteringNothingEvent,
    DeclutteringSession,
    DeclutteringSessionClose,
    DeclutteringSessionEvent,
    DeclutteringSessionList,
    DeclutteringSessionResult,
    DeclutteringSessionStart,
    DeclutteringStartEvent,
    DeclutteringStepEvent,
    DeclutteringTurn,
    DeclutteringTurnResult,
    Trial,
    TrialEnd,
    TrialExtension,
    TrialList,
    TrialNeed,
)
from app.decluttering.sessions import (
    append_turn,
    close_session,
    create_session,
    find_open_session,
    find_session,
    list_sessions,
    open_messages,
    run_session_turn,
    session_response,
    summary_response,
)
from app.decluttering.targets import pick_target, read_shortlist
from app.decluttering.trials import (
    end_date_problem,
    end_trial,
    extend_trial,
    find_active_trial,
    list_active_trials,
    open_substitutes,
    record_need,
)
from app.dependencies import (
    AccountKey,
    CurrentAccount,
    HttpClientDep,
    RecordUsage,
    SettingsDep,
    UsageRecorder,
    require_client_header,
)
from app.errors import (
    ApiError,
    ErrorCode,
    ErrorDetail,
    FieldError,
    error_responses,
    invalid_request,
)
from app.llm.embeddings import EmbeddingsDep, OpenRouterEmbeddings
from app.llm.tracing import Tracing, TracingDep
from app.request_limit import within_request_limit
from app.responses import AsciiJSONResponse, ascii_event
from app.schemas import Usage, unix_ms
from app.search.index import embed_item

router = APIRouter()

SessionId = Annotated[uuid.UUID, Path(description="The session's ID")]
TrialId = Annotated[uuid.UUID, Path(description="The trial's ID")]

# The errors of a turn's run, and of the model that is not there without a key
TURN_ERRORS = (
    "call_limit_exceeded",
    "invalid_model_output",
    "provider_error",
    "provider_timeout",
    "not_configured",
)


@dataclass
class StartRun:
    """A start's run, as its end needs it: what the assessment billed, with the code of a failed
    call, the trace of the opening turn, the session the run opened, until its opening turn is
    stored, and the error code of a start that failed."""

    assessment: list[Billed] = field(default_factory=list)
    trace: Trace = field(default_factory=Trace)
    stored: models.DeclutteringSession | None = None
    error_code: ErrorCode | None = None

    @property
    def billed(self) -> Trace:
        """The assessment's call and the opening turn's, as one trace."""
        return Trace(billed=[*self.assessment, *self.trace.billed])

    def usage(self, model: str) -> Usage | None:
        """What the start billed in all, under the chat model's name."""
        return sum_usage(self.billed, model)


async def start_run(record_usage: UsageRecorder, session: SessionDep) -> AsyncIterator[StartRun]:
    """The request's run, whose billed calls are recorded, and whose session without its
    opening turn is deleted, once the response has ended, however it ended, as the assistant's
    billed calls are: the route's generator cannot do it, because the client's leaving cancels
    it, at any await."""
    run = StartRun()
    try:
        yield run
    finally:
        if run.stored is not None:
            # The opening turn failed, or the client left during it: a session without its
            # turn is nothing to show. A trial that the turn started stays, without its session.
            await session.delete(run.stored)
            await session.commit()
        await record_billed(record_usage, run.billed, run.error_code)


StartRunDep = Annotated[StartRun, Depends(start_run)]


async def _session(
    session: AsyncSession, account_id: uuid.UUID, session_id: uuid.UUID
) -> models.DeclutteringSession:
    stored = await find_session(session, account_id, session_id)
    if stored is None:
        raise ApiError("not_found", "No session has this ID.")
    return stored


async def _turn(
    request: Request,
    stored: models.DeclutteringSession,
    text: str,
    *,
    session: AsyncSession,
    settings: SettingsDep,
    model: BaseChatModel,
    open_session: SessionmakerDep,
    key: Key,
    embeddings: OpenRouterEmbeddings,
    tracing: Tracing | None,
    trace: Trace,
    record_usage: RecordUsage | None,
    background_tasks: BackgroundTasks,
) -> tuple[DeclutteringTurn, Usage | None]:
    """Run a turn on the session, record what it billed through `record_usage`, when given,
    log it, store it with what it billed, and schedule the embedding of the items that got a
    note. Raises ApiError as the run does, with what the failed run billed on the error."""
    log: dict[str, object] = request.state.log_fields
    log["model"] = settings.chat_model
    # The turns before this one
    log["turn_count"] = len(open_messages(key, stored))
    now = datetime.now(UTC)
    try:
        outcome = await run_session_turn(
            session,
            stored,
            text,
            model=model,
            settings=settings,
            open_session=open_session,
            key=key,
            embedding_model=embeddings.model,
            trace=trace,
            # The trace's ID is the request's, the one in X-Request-ID and the request log.
            tracer=None if tracing is None else tracing.tracer(),
            run_id=uuid.UUID(request.state.request_id),
            now=now,
        )
    except ApiError as error:
        if record_usage is not None:
            await record_billed(record_usage, trace, error.code)
        _log_turn(log, trace)
        error.usage = sum_usage(trace, settings.chat_model)
        raise
    if record_usage is not None:
        await record_billed(record_usage, trace, None)
    _log_turn(log, trace)
    turn = outcome.turn
    log["reply_length"] = len(turn.reply)
    log["asked_question"] = turn.question is not None
    log["saved_note_count"] = len(turn.saved_notes)
    log["started_trial_count"] = len(turn.trials)
    usage = sum_usage(trace, settings.chat_model)
    append_turn(key, stored, text, turn, usage, now)
    await session.commit()
    # After the response, so that a slow or failed embedding never holds up the turn
    for item_id, item_text in outcome.to_embed.items():
        background_tasks.add_task(
            embed_item, embeddings, open_session, key, stored.account_id, item_id, item_text
        )
    return turn, usage


def _log_turn(log: dict[str, object], trace: Trace) -> None:
    log["model_call_count"] = trace.model_calls
    log["tool_call_count"] = len(trace.calls)


@router.post(
    "/api/decluttering/sessions",
    response_class=EventSourceResponse,
    responses=error_responses(
        "invalid_request", "unauthorized", "forbidden", "rate_limited", "not_configured"
    ),
    dependencies=[Depends(require_client_header), Depends(within_request_limit)],
)
async def start_decluttering_session(
    request: Request,
    background_tasks: BackgroundTasks,
    account: CurrentAccount,
    key: AccountKey,
    session: SessionDep,
    open_session: SessionmakerDep,
    settings: SettingsDep,
    model: DeclutteringModelDep,
    embeddings: EmbeddingsDep,
    http_client: HttpClientDep,
    tracing: TracingDep,
    run: StartRunDep,
    body: DeclutteringSessionStart | None = None,
) -> AsyncIterable[DeclutteringStartEvent]:
    """Find an item to let go and start a session on it, following the start as server-sent
    events.

    Each event's data is a JSON object with its `type`: a `step` as each step begins, then one
    last event: the `session`, a `nothing` when nothing stands out, or an `error` with the API's
    error body and the code `invalid_request`, `invalid_model_output`, `sensitive_content`,
    `call_limit_exceeded`, `provider_error` or `provider_timeout`. The response is 200 once the
    run starts: only a request that fails before it gets an error status. A comment line keeps
    the connection alive every 15 seconds.

    The steps: `replacements`, which reads the catalog and, for every item that is in no trial
    and that no session or trial settled, the other items with a function near one of its own,
    and shortlists the items that those could replace by the rules of
    `app/decluttering/shortlist.py`; `assessment`, one call to the chat model, which judges for
    each shortlisted item whether the replacements cover what it does for the person; and
    `opening`, the session on the first item the assessment is confident about, else the first
    it is tentative about, whose opening turn is the agent's view of the item. With a body, the
    run looks among the items it names, which must be the account's, otherwise `invalid_request`
    with the code `unknown_item`; with one item, that item is the target, whatever the
    assessment says, and an open session on it is returned instead of a new one. Without a
    shortlisted item there is no model call, and the `nothing` event says `no_replacements`;
    without a confident or tentative assessment, `no_recommendation`.

    The agent reads the whole catalog with its notes and the active trials, and writes through
    its tools: a note on an item or about the person, with the source `decluttering`, and a
    trial, once the person agrees. Each model call that the provider billed counts in
    `GET /api/usage`, under `decluttering`, in a failed request too. A failed opening turn
    leaves no session. Without an OpenRouter key, 503 `not_configured` before any work.
    """
    log: dict[str, object] = request.state.log_fields
    log["model"] = settings.chat_model
    item_ids = None if body is None else body.item_ids
    log["chosen_count"] = 0 if item_ids is None else len(item_ids)
    now = datetime.now(UTC)
    try:
        yield ascii_event(DeclutteringStepEvent(type="step", step="replacements"))
        candidates = await read_shortlist(
            session,
            key,
            account.id,
            item_ids,
            model=embeddings.model,
            threshold=settings.function_match_threshold,
            now=now,
        )
        if candidates.chosen:
            found = await find_open_session(session, account.id, candidates.listed[0].item.id)
            if found is not None:
                await session.commit()
                log["reopened"] = True
                result = DeclutteringSessionResult(**dict(session_response(key, found)), usage=None)
                yield ascii_event(DeclutteringSessionEvent(type="session", session=result))
                return
        # Ends the read's transaction, so that none is open during the model call (ADR-0007).
        await session.commit()
        log["item_count"] = len(candidates.items)
        log["candidate_count"] = len(candidates.listed)
        if not candidates.listed:
            yield ascii_event(
                DeclutteringNothingEvent(type="nothing", reason="no_replacements", usage=None)
            )
            return
        yield ascii_event(DeclutteringStepEvent(type="step", step="assessment"))
        try:
            assessed = await assess(
                http_client,
                settings,
                candidates.listed,
                candidates.items,
                candidates.profile_notes,
                now.date(),
                log,
            )
        except ApiError as error:
            if error.usage is not None:
                run.assessment.append(Billed("decluttering", error.usage, error.code))
            raise
        if assessed.usage is not None:
            run.assessment.append(Billed("decluttering", assessed.usage, None))
        target = pick_target(candidates, assessed.assessments)
        if target is None:
            if candidates.chosen:
                raise ApiError("invalid_model_output", "The model did not assess the item.")
            yield ascii_event(
                DeclutteringNothingEvent(
                    type="nothing", reason="no_recommendation", usage=assessed.usage
                )
            )
            return
        log["verdict"] = target.assessment.verdict
        yield ascii_event(DeclutteringStepEvent(type="step", step="opening"))
        stored = await create_session(session, key, account.id, target, now)
        await session.commit()
        run.stored = stored
        await _turn(
            request,
            stored,
            OPENING,
            session=session,
            settings=settings,
            model=model,
            open_session=open_session,
            key=key,
            embeddings=embeddings,
            tracing=tracing,
            trace=run.trace,
            record_usage=None,
            background_tasks=background_tasks,
        )
        run.stored = None
        result = DeclutteringSessionResult(
            **dict(session_response(key, stored)), usage=run.usage(settings.chat_model)
        )
        yield ascii_event(DeclutteringSessionEvent(type="session", session=result))
    except ApiError as error:
        run.error_code = error.code
        log["error_code"] = error.code
        failure = DeclutteringErrorEvent(
            type="error",
            error=ErrorDetail(code=error.code, message=error.message, details=error.details),
            usage=run.usage(settings.chat_model),
        )
        yield ascii_event(failure)
    except asyncio.CancelledError:
        # The client left, or the server is stopping. Nothing to await here: a cancelled
        # generator is cancelled again at its next await. The run's end deletes the session
        # without its opening turn.
        log["cancelled"] = True
        raise


@router.get(
    "/api/decluttering/sessions",
    response_class=AsciiJSONResponse,
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def list_decluttering_sessions(
    account: CurrentAccount, key: AccountKey, session: SessionDep
) -> DeclutteringSessionList:
    """The account's sessions without their turns, the open ones first, the last updated at
    the top of each part."""
    stored = await list_sessions(session, account.id)
    return DeclutteringSessionList(sessions=[summary_response(key, found) for found in stored])


@router.get(
    "/api/decluttering/sessions/{session_id}",
    response_class=AsciiJSONResponse,
    responses=error_responses("unauthorized", "forbidden", "not_found"),
    dependencies=[Depends(require_client_header)],
)
async def read_decluttering_session(
    session_id: SessionId, account: CurrentAccount, key: AccountKey, session: SessionDep
) -> DeclutteringSession:
    """The session with its turns, the opening turn first. A session that is not the
    account's gets 404."""
    return session_response(key, await _session(session, account.id, session_id))


@router.post(
    "/api/decluttering/sessions/{session_id}/messages",
    response_class=AsciiJSONResponse,
    responses=error_responses(
        "invalid_request", "unauthorized", "forbidden", "rate_limited", "not_found", *TURN_ERRORS
    ),
    dependencies=[Depends(require_client_header), Depends(within_request_limit)],
)
async def send_decluttering_message(
    session_id: SessionId,
    body: DeclutteringMessageInput,
    request: Request,
    background_tasks: BackgroundTasks,
    account: CurrentAccount,
    key: AccountKey,
    session: SessionDep,
    open_session: SessionmakerDep,
    settings: SettingsDep,
    model: DeclutteringModelDep,
    embeddings: EmbeddingsDep,
    tracing: TracingDep,
    record_usage: UsageRecorder,
) -> DeclutteringTurnResult:
    """Say something in the session and get the agent's turn on it: its reply, its question,
    and what its tools wrote. The agent reads the session's last ten turns and the catalog as
    it is now.

    A failed turn leaves the session as it was, and what the tools wrote before the failure
    stays in the catalog. A closed session gets 400 `invalid_request`, and a session that is
    not the account's 404.
    """
    stored = await _session(session, account.id, session_id)
    if stored.status == "closed":
        problem = FieldError(
            field="path.session_id", code="session_closed", message="The session is closed"
        )
        raise invalid_request([problem])
    turn, usage = await _turn(
        request,
        stored,
        body.text,
        session=session,
        settings=settings,
        model=model,
        open_session=open_session,
        key=key,
        embeddings=embeddings,
        tracing=tracing,
        trace=Trace(),
        record_usage=record_usage,
        background_tasks=background_tasks,
    )
    return DeclutteringTurnResult(**dict(turn), usage=usage)


@router.post(
    "/api/decluttering/sessions/{session_id}/close",
    status_code=204,
    responses=error_responses("invalid_request", "unauthorized", "forbidden", "not_found"),
    dependencies=[Depends(require_client_header)],
)
async def close_decluttering_session(
    session_id: SessionId,
    account: CurrentAccount,
    session: SessionDep,
    body: DeclutteringSessionClose | None = None,
) -> None:
    """Close the session with the person's decision: `keep` the item, which no run targets
    again until the item is edited, `skip` it, which no run targets again for thirty days, or
    none, without a body. It takes no more messages, and stays readable with its outcome.
    Closing it again changes nothing. A session that is not the account's gets 404."""
    stored = await _session(session, account.id, session_id)
    close_session(stored, None if body is None else body.outcome, datetime.now(UTC))
    await session.commit()


def _trial(key: Key, trial: models.Trial, item: models.Item) -> Trial:
    thumbnail = open_thumbnail(key, item.id, item.thumbnail)
    return Trial(
        id=trial.id,
        item_id=item.id,
        item_name=open_content(key, item.id, item.payload).name,
        item_thumbnail=None if thumbnail is None else thumbnail_data_url(thumbnail),
        started_at=unix_ms(trial.started_at),
        ends_on=trial.ends_on,
        substitutes=open_substitutes(key, trial),
    )


async def _active_trial(
    session: AsyncSession, account_id: uuid.UUID, trial_id: uuid.UUID
) -> tuple[models.Trial, models.Item]:
    found = await find_active_trial(session, account_id, trial_id)
    if found is None:
        raise ApiError("not_found", "No active trial has this ID.")
    return found


@router.get(
    "/api/decluttering/trials",
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def list_trials(account: CurrentAccount, key: AccountKey, session: SessionDep) -> TrialList:
    """The active trials, the one that ends first at the top, each with its item's name and
    thumbnail. A trial starts in a decluttering session."""
    trials = await list_active_trials(session, account.id)
    return TrialList(trials=[_trial(key, trial, item) for trial, item in trials])


@router.post(
    "/api/decluttering/trials/{trial_id}/needed",
    responses=error_responses("invalid_request", "unauthorized", "forbidden", "not_found"),
    dependencies=[Depends(require_client_header)],
)
async def record_trial_need(
    trial_id: TrialId,
    body: TrialNeed,
    background_tasks: BackgroundTasks,
    account: CurrentAccount,
    key: AccountKey,
    session: SessionDep,
    open_session: SessionmakerDep,
    embeddings: EmbeddingsDep,
) -> Trial:
    """The item was needed: write what for as a note on the item, "Needed during the trial on
    {date}: {what}", with the source `user`, and keep the trial running. The item is embedded
    again after the response, as after a save. A trial that is not the account's or has ended
    gets 404, and an item with its limit of notes 400 `invalid_request`.
    """
    trial, item = await _active_trial(session, account.id, trial_id)
    now = datetime.now(UTC)
    try:
        await record_need(session, key, account.id, item.id, body.what, now)
    except NotesFull:
        message = f"The item has {MAX_NOTES_PER_ITEM} notes already"
        problem = FieldError(field="body.what", code="too_many_notes", message=message)
        raise invalid_request([problem]) from None
    text = await mark_edited(session, key, account.id, item.id, now, embeddings.model)
    response = _trial(key, trial, item)
    await session.commit()
    # After the response, so that a slow or failed embedding never holds up the note
    if text is not None:
        background_tasks.add_task(
            embed_item, embeddings, open_session, key, account.id, item.id, text
        )
    return response


@router.post(
    "/api/decluttering/trials/{trial_id}/extend",
    responses=error_responses("invalid_request", "unauthorized", "forbidden", "not_found"),
    dependencies=[Depends(require_client_header)],
)
async def move_trial_end(
    trial_id: TrialId,
    body: TrialExtension,
    account: CurrentAccount,
    key: AccountKey,
    session: SessionDep,
) -> Trial:
    """Move the trial's last day, to a day after today and at most a year ahead, otherwise 400
    `invalid_request`. A trial that is not the account's or has ended gets 404."""
    trial, item = await _active_trial(session, account.id, trial_id)
    problem = end_date_problem(body.ends_on, datetime.now(UTC).date(), "body.endsOn")
    if problem is not None:
        raise invalid_request([problem])
    extend_trial(trial, body.ends_on)
    response = _trial(key, trial, item)
    await session.commit()
    return response


@router.post(
    "/api/decluttering/trials/{trial_id}/end",
    status_code=204,
    responses=error_responses("invalid_request", "unauthorized", "forbidden", "not_found"),
    dependencies=[Depends(require_client_header)],
)
async def finish_trial(
    trial_id: TrialId, body: TrialEnd, account: CurrentAccount, session: SessionDep
) -> None:
    """End the trial with the person's decision, `keep` or `part`. The item stays in the
    catalog either way, and deleting it is the person's step; it can start a new trial later.
    A trial that is not the account's or has ended gets 404."""
    trial, _item = await _active_trial(session, account.id, trial_id)
    end_trial(trial, body.outcome, datetime.now(UTC))
    await session.commit()
