"""The routes of the excess review: the analysis, which runs the discovery over the account's
catalog and keeps its latest result, and the trials, living without an item for a while."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.catalog.fields import MAX_NOTES_PER_ITEM
from app.catalog.notes import NotesFull
from app.catalog.schemas import thumbnail_data_url
from app.db import SessionDep, SessionmakerDep
from app.dependencies import (
    CurrentAccount,
    HttpClientDep,
    SettingsDep,
    UsageRecorder,
    require_client_header,
)
from app.errors import ApiError, FieldError, error_responses, invalid_request
from app.llm.embeddings import EmbeddingsDep
from app.llm.openrouter import api_key
from app.responses import AsciiJSONResponse
from app.review.analyses import analysis_response, read_analysis, read_catalog, save_analysis
from app.review.discovery import discover
from app.review.schemas import (
    ReviewAnalysis,
    ReviewAnalysisResult,
    ReviewGroup,
    Trial,
    TrialEnd,
    TrialExtension,
    TrialList,
    TrialNeed,
)
from app.review.trials import (
    active_trials,
    end_date_problem,
    end_trial,
    extend_trial,
    find_active_trial,
    list_active_trials,
    record_need,
)
from app.schemas import Usage, unix_ms
from app.search.index import delete_stale_entry, embed_item

router = APIRouter()

# A discovery needs at least this many items: a group has two.
MIN_ITEMS = 2

TrialId = Annotated[uuid.UUID, Path(description="The trial's ID")]


@router.post(
    "/api/review/analysis",
    response_class=AsciiJSONResponse,
    responses=error_responses(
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
) -> ReviewAnalysisResult:
    """Run the discovery over the account's catalog, store the result as the account's analysis,
    in place of the last one, and return it.

    One call to the chat model, with every item, its notes, the notes about the person and the
    active trials, whose items the discovery treats as absent. A catalog of fewer than two
    items gets an empty analysis without a call. The call that the provider billed counts in
    `GET /api/usage`, a failed one too. Without an OpenRouter key, the answer is 503
    `not_configured` before any work.
    """
    api_key(settings)
    log: dict[str, object] = request.state.log_fields
    log["model"] = settings.chat_model
    items, profile_notes = await read_catalog(session, account.id)
    trials = await active_trials(session, account.id)
    # Ends the read's transaction, so that none is open during the model call (ADR-0007).
    await session.commit()
    log["item_count"] = len(items)
    now = datetime.now(UTC)
    groups: list[ReviewGroup] = []
    usage: Usage | None = None
    if len(items) >= MIN_ITEMS:
        try:
            discovery = await discover(
                http_client, settings, items, profile_notes, trials, now.date(), log
            )
        except ApiError as error:
            if error.usage is not None:
                await record_usage("review", error.usage, error.code)
            raise
        if discovery.usage is not None:
            await record_usage("review", discovery.usage, None)
        groups, usage = discovery.groups, discovery.usage
    await save_analysis(session, account.id, settings.chat_model, groups, now)
    await session.commit()
    return ReviewAnalysisResult(
        created_at=unix_ms(now), model=settings.chat_model, groups=groups, usage=usage
    )


@router.get(
    "/api/review/analysis",
    response_class=AsciiJSONResponse,
    responses=error_responses("unauthorized", "forbidden", "not_found"),
    dependencies=[Depends(require_client_header)],
)
async def read_latest_analysis(account: CurrentAccount, session: SessionDep) -> ReviewAnalysis:
    """The account's latest analysis. An account that has run none gets 404 `not_found`."""
    stored = await read_analysis(session, account.id)
    if stored is None:
        raise ApiError("not_found", "The account has no analysis yet.")
    return analysis_response(stored)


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
    "/api/review/trials",
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def list_trials(account: CurrentAccount, session: SessionDep) -> TrialList:
    """The active trials, the one that ends first at the top, each with its item's name and
    thumbnail. A trial starts in a review session."""
    trials = await list_active_trials(session, account.id)
    return TrialList(trials=[_trial(trial, item) for trial, item in trials])


@router.post(
    "/api/review/trials/{trial_id}/needed",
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
    "/api/review/trials/{trial_id}/extend",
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
    "/api/review/trials/{trial_id}/end",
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
