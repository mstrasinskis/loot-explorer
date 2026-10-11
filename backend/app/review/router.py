"""The routes of the excess review: the analysis, which runs the discovery over the account's
catalog and keeps its latest result."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request

from app.db import SessionDep
from app.dependencies import (
    CurrentAccount,
    HttpClientDep,
    SettingsDep,
    UsageRecorder,
    require_client_header,
)
from app.errors import ApiError, error_responses
from app.llm.openrouter import api_key
from app.responses import AsciiJSONResponse
from app.review.analyses import analysis_response, read_analysis, read_catalog, save_analysis
from app.review.discovery import discover
from app.review.schemas import ReviewAnalysis, ReviewAnalysisResult, ReviewGroup
from app.schemas import Usage, unix_ms

router = APIRouter()

# A discovery needs at least this many items: a group has two.
MIN_ITEMS = 2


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

    One call to the chat model, with every item, its notes and the notes about the person. A
    catalog of fewer than two items gets an empty analysis without a call. The call that the
    provider billed counts in `GET /api/usage`, a failed one too. Without an OpenRouter key, the
    answer is 503 `not_configured` before any work.
    """
    api_key(settings)
    log: dict[str, object] = request.state.log_fields
    log["model"] = settings.chat_model
    items, profile_notes = await read_catalog(session, account.id)
    # Ends the read's transaction, so that none is open during the model call (ADR-0007).
    await session.commit()
    log["item_count"] = len(items)
    now = datetime.now(UTC)
    groups: list[ReviewGroup] = []
    usage: Usage | None = None
    if len(items) >= MIN_ITEMS:
        try:
            discovery = await discover(
                http_client, settings, items, profile_notes, [], now.date(), log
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
