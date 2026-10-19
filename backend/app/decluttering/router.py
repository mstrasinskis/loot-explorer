"""The routes of decluttering: the analysis, which runs the discovery over the account's
catalog and keeps its latest result, the sessions, in which the agent reviews one group with the
person, and the trials, living without an item for a while."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Request
from langchain_core.language_models import BaseChatModel
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.assistant.tools import Trace, record_billed, sum_usage
from app.catalog.fields import MAX_NOTES_PER_ITEM
from app.catalog.notes import NotesFull
from app.catalog.schemas import thumbnail_data_url
from app.db import SessionDep, SessionmakerDep
from app.decluttering.agent import OPENING, DeclutteringModelDep
from app.decluttering.analyses import analysis_response, read_analysis, save_analysis
from app.decluttering.catalog import read_catalog
from app.decluttering.discovery import discover
from app.decluttering.schemas import (
    MIN_ITEMS,
    DeclutteringAnalysis,
    DeclutteringAnalysisInput,
    DeclutteringGroup,
    DeclutteringMessageInput,
    DeclutteringSession,
    DeclutteringSessionList,
    DeclutteringSessionResult,
    DeclutteringSessionStart,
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
    find_session,
    list_sessions,
    run_session_turn,
    session_response,
    summary_response,
)
from app.decluttering.trials import (
    active_trials,
    end_date_problem,
    end_trial,
    extend_trial,
    find_active_trial,
    list_active_trials,
    record_need,
)
from app.dependencies import (
    CurrentAccount,
    HttpClientDep,
    RecordUsage,
    SettingsDep,
    UsageRecorder,
    require_client_header,
)
from app.errors import ApiError, FieldError, error_responses, invalid_request
from app.llm.embeddings import EmbeddingsDep, OpenRouterEmbeddings
from app.llm.openrouter import api_key
from app.llm.tracing import Tracing, TracingDep
from app.responses import AsciiJSONResponse
from app.schemas import Usage, unix_ms
from app.search.index import delete_stale_entry, embed_item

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


@router.post(
    "/api/decluttering/analysis",
    response_class=AsciiJSONResponse,
    responses=error_responses(
        "invalid_request",
        "unauthorized",
        "forbidden",
        "sensitive_content",
        "invalid_model_output",
        "provider_error",
        "provider_timeout",
        "not_configured",
    ),
    dependencies=[Depends(require_client_header)],
)
async def run_analysis(
    request: Request,
    account: CurrentAccount,
    session: SessionDep,
    settings: SettingsDep,
    http_client: HttpClientDep,
    record_usage: UsageRecorder,
    body: DeclutteringAnalysisInput | None = None,
) -> DeclutteringAnalysis:
    """Run the discovery over the account's catalog, or over the items the body names, store the
    result as the account's analysis, in place of the last one, with what the run billed, and
    return it.

    One call to the chat model, with every item, its notes, the notes about the person and the
    active trials, whose items the discovery treats as absent. With a body, the call holds the
    named items alone, which must be the account's, at least two, each once, otherwise 400
    `invalid_request`, and the analysis keeps their IDs. A catalog of fewer than two items gets
    an empty analysis without a call. The call that the provider billed counts in
    `GET /api/usage`, a failed one too. Without an OpenRouter key, the answer is 503
    `not_configured` before any work.
    """
    api_key(settings)
    log: dict[str, object] = request.state.log_fields
    log["model"] = settings.chat_model
    items, profile_notes = await read_catalog(session, account.id)
    trials = await active_trials(session, account.id)
    catalog_size: int | None = None
    if body is not None:
        known = {item.id for item in items}
        unknown = [item_id for item_id in body.item_ids if item_id not in known]
        if unknown:
            message = f"{len(unknown)} of the items are not in the catalog"
            problem = FieldError(field="body.itemIds", code="unknown_item", message=message)
            raise invalid_request([problem])
        chosen = set(body.item_ids)
        catalog_size = len(items)
        items = [item for item in items if item.id in chosen]
    # Ends the read's transaction, so that none is open during the model call (ADR-0007).
    await session.commit()
    log["item_count"] = len(items)
    log["chosen"] = body is not None
    now = datetime.now(UTC)
    groups: list[DeclutteringGroup] = []
    usage: Usage | None = None
    if len(items) >= MIN_ITEMS:
        try:
            discovery = await discover(
                http_client,
                settings,
                items,
                profile_notes,
                trials,
                now.date(),
                log,
                catalog_size=catalog_size,
            )
        except ApiError as error:
            if error.usage is not None:
                await record_usage("decluttering", error.usage, error.code)
            raise
        if discovery.usage is not None:
            await record_usage("decluttering", discovery.usage, None)
        groups, usage = discovery.groups, discovery.usage
    item_ids = None if body is None else body.item_ids
    await save_analysis(session, account.id, settings.chat_model, groups, now, item_ids, usage)
    await session.commit()
    return DeclutteringAnalysis(
        created_at=unix_ms(now),
        model=settings.chat_model,
        item_ids=item_ids,
        groups=groups,
        usage=usage,
    )


@router.get(
    "/api/decluttering/analysis",
    response_class=AsciiJSONResponse,
    responses=error_responses("unauthorized", "forbidden", "not_found"),
    dependencies=[Depends(require_client_header)],
)
async def read_latest_analysis(
    account: CurrentAccount, session: SessionDep
) -> DeclutteringAnalysis:
    """The account's latest analysis, with what its run billed. An account that has run none
    gets 404 `not_found`."""
    stored = await read_analysis(session, account.id)
    if stored is None:
        raise ApiError("not_found", "The account has no analysis yet.")
    return analysis_response(stored)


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
    embeddings: OpenRouterEmbeddings,
    tracing: Tracing | None,
    record_usage: RecordUsage,
    background_tasks: BackgroundTasks,
) -> tuple[DeclutteringTurn, Usage | None]:
    """Run a turn on the session, record what it billed, log it, store it with what it billed,
    and schedule the embedding of the items that got a note. Raises ApiError as the run does,
    with what the failed run billed on the error."""
    log: dict[str, object] = request.state.log_fields
    log["model"] = settings.chat_model
    # The turns before this one
    log["turn_count"] = len(stored.messages)
    trace = Trace()
    now = datetime.now(UTC)
    try:
        outcome = await run_session_turn(
            session,
            stored,
            text,
            model=model,
            settings=settings,
            open_session=open_session,
            embedding_model=embeddings.model,
            trace=trace,
            # The trace's ID is the request's, the one in X-Request-ID and the request log.
            tracer=None if tracing is None else tracing.tracer(),
            run_id=uuid.UUID(request.state.request_id),
            now=now,
        )
    except ApiError as error:
        await record_billed(record_usage, trace, error.code)
        _log_turn(log, trace)
        error.usage = sum_usage(trace, settings.chat_model)
        raise
    await record_billed(record_usage, trace, None)
    _log_turn(log, trace)
    turn = outcome.turn
    log["reply_length"] = len(turn.reply)
    log["asked_question"] = turn.question is not None
    log["candidate_count"] = len(turn.candidates)
    log["dropped_ids"] = outcome.dropped_ids
    log["saved_note_count"] = len(turn.saved_notes)
    log["started_trial_count"] = len(turn.trials)
    usage = sum_usage(trace, settings.chat_model)
    append_turn(stored, text, turn, usage, now)
    await session.commit()
    # After the response, so that a slow or failed embedding never holds up the turn
    for item_id, item_text in outcome.to_embed.items():
        background_tasks.add_task(
            embed_item, embeddings, open_session, stored.account_id, item_id, item_text
        )
    return turn, usage


def _log_turn(log: dict[str, object], trace: Trace) -> None:
    log["model_call_count"] = trace.model_calls
    log["tool_call_count"] = len(trace.calls)


@router.post(
    "/api/decluttering/sessions",
    status_code=201,
    response_class=AsciiJSONResponse,
    responses=error_responses(
        "invalid_request", "unauthorized", "forbidden", "not_found", *TURN_ERRORS
    ),
    dependencies=[Depends(require_client_header)],
)
async def start_decluttering_session(
    body: DeclutteringSessionStart,
    request: Request,
    background_tasks: BackgroundTasks,
    account: CurrentAccount,
    session: SessionDep,
    open_session: SessionmakerDep,
    settings: SettingsDep,
    model: DeclutteringModelDep,
    embeddings: EmbeddingsDep,
    tracing: TracingDep,
    record_usage: UsageRecorder,
) -> DeclutteringSessionResult:
    """Start a session on a group of the latest analysis, by its index, and run the opening
    turn: the agent ranks the group's items as candidates and asks its first question. The
    session keeps the group as the analysis proposed it, so a later analysis does not change
    it.

    The agent reads the whole catalog with its notes and the active trials, and writes through
    its tools: a note on an item or about the person, with the source `decluttering`, and a trial,
    once the person agrees. Each model call that the provider billed counts in `GET /api/usage`,
    under `decluttering`, in a failed request too. A failed opening turn leaves no session. Without
    an analysis, 404 `not_found`; with an index past the analysis's groups, 400
    `invalid_request`. Without an OpenRouter key, 503 `not_configured` before any work.
    """
    analysis = await read_analysis(session, account.id)
    if analysis is None:
        raise ApiError("not_found", "The account has no analysis yet.")
    if body.group_index >= len(analysis.groups):
        message = f"The analysis has {len(analysis.groups)} groups"
        problem = FieldError(field="body.groupIndex", code="unknown_group", message=message)
        raise invalid_request([problem])
    group = DeclutteringGroup.model_validate(analysis.groups[body.group_index])
    stored = await create_session(session, account.id, group, datetime.now(UTC))
    # The row is there before the turn, so that a trial the turn starts can name it.
    await session.commit()
    try:
        _turn_result, usage = await _turn(
            request,
            stored,
            OPENING,
            session=session,
            settings=settings,
            model=model,
            open_session=open_session,
            embeddings=embeddings,
            tracing=tracing,
            record_usage=record_usage,
            background_tasks=background_tasks,
        )
    except ApiError:
        # A session without its opening turn is nothing to show. A trial that the turn started
        # stays, without its session.
        await session.delete(stored)
        await session.commit()
        raise
    return DeclutteringSessionResult(**dict(session_response(stored)), usage=usage)


@router.get(
    "/api/decluttering/sessions",
    response_class=AsciiJSONResponse,
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def list_decluttering_sessions(
    account: CurrentAccount, session: SessionDep
) -> DeclutteringSessionList:
    """The account's sessions without their turns, the open ones first, the last updated at
    the top of each part."""
    stored = await list_sessions(session, account.id)
    return DeclutteringSessionList(sessions=[summary_response(found) for found in stored])


@router.get(
    "/api/decluttering/sessions/{session_id}",
    response_class=AsciiJSONResponse,
    responses=error_responses("unauthorized", "forbidden", "not_found"),
    dependencies=[Depends(require_client_header)],
)
async def read_decluttering_session(
    session_id: SessionId, account: CurrentAccount, session: SessionDep
) -> DeclutteringSession:
    """The session with its turns, the opening turn first. A session that is not the
    account's gets 404."""
    return session_response(await _session(session, account.id, session_id))


@router.post(
    "/api/decluttering/sessions/{session_id}/messages",
    response_class=AsciiJSONResponse,
    responses=error_responses(
        "invalid_request", "unauthorized", "forbidden", "not_found", *TURN_ERRORS
    ),
    dependencies=[Depends(require_client_header)],
)
async def send_decluttering_message(
    session_id: SessionId,
    body: DeclutteringMessageInput,
    request: Request,
    background_tasks: BackgroundTasks,
    account: CurrentAccount,
    session: SessionDep,
    open_session: SessionmakerDep,
    settings: SettingsDep,
    model: DeclutteringModelDep,
    embeddings: EmbeddingsDep,
    tracing: TracingDep,
    record_usage: UsageRecorder,
) -> DeclutteringTurnResult:
    """Say something in the session and get the agent's turn on it: its reply, the candidates
    in their new order, its question, and what its tools wrote. The agent reads the session's
    last ten turns and the catalog as it is now.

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
        embeddings=embeddings,
        tracing=tracing,
        record_usage=record_usage,
        background_tasks=background_tasks,
    )
    return DeclutteringTurnResult(**dict(turn), usage=usage)


@router.post(
    "/api/decluttering/sessions/{session_id}/close",
    status_code=204,
    responses=error_responses("unauthorized", "forbidden", "not_found"),
    dependencies=[Depends(require_client_header)],
)
async def close_decluttering_session(
    session_id: SessionId, account: CurrentAccount, session: SessionDep
) -> None:
    """Close the session: it takes no more messages, and stays readable. Closing it again
    changes nothing. A session that is not the account's gets 404."""
    stored = await _session(session, account.id, session_id)
    close_session(stored, datetime.now(UTC))
    await session.commit()


def _trial(trial: models.Trial, item: models.Item) -> Trial:
    return Trial(
        id=trial.id,
        item_id=item.id,
        item_name=item.name,
        item_thumbnail=None if item.thumbnail is None else thumbnail_data_url(item.thumbnail),
        started_at=unix_ms(trial.started_at),
        ends_on=trial.ends_on,
        substitutes=trial.substitutes,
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
async def list_trials(account: CurrentAccount, session: SessionDep) -> TrialList:
    """The active trials, the one that ends first at the top, each with its item's name and
    thumbnail. A trial starts in a decluttering session."""
    trials = await list_active_trials(session, account.id)
    return TrialList(trials=[_trial(trial, item) for trial, item in trials])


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
        await record_need(session, account.id, item, body.what, now)
    except NotesFull:
        message = f"The item has {MAX_NOTES_PER_ITEM} notes already"
        problem = FieldError(field="body.what", code="too_many_notes", message=message)
        raise invalid_request([problem]) from None
    await session.refresh(item, ["notes"])
    item.last_edited_time = unix_ms(now)
    text = await delete_stale_entry(session, item, embeddings.model)
    response = _trial(trial, item)
    await session.commit()
    # After the response, so that a slow or failed embedding never holds up the note
    if text is not None:
        background_tasks.add_task(embed_item, embeddings, open_session, account.id, item.id, text)
    return response


@router.post(
    "/api/decluttering/trials/{trial_id}/extend",
    responses=error_responses("invalid_request", "unauthorized", "forbidden", "not_found"),
    dependencies=[Depends(require_client_header)],
)
async def move_trial_end(
    trial_id: TrialId, body: TrialExtension, account: CurrentAccount, session: SessionDep
) -> Trial:
    """Move the trial's last day, to a day after today and at most a year ahead, otherwise 400
    `invalid_request`. A trial that is not the account's or has ended gets 404."""
    trial, item = await _active_trial(session, account.id, trial_id)
    problem = end_date_problem(body.ends_on, datetime.now(UTC).date(), "body.endsOn")
    if problem is not None:
        raise invalid_request([problem])
    extend_trial(trial, body.ends_on)
    response = _trial(trial, item)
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
