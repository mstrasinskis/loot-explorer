"""The route of the functions: the refresh, which runs over the account's items and streams
each item's step as a server-sent event."""

import asyncio
from collections.abc import AsyncIterable, Sequence
from contextlib import aclosing

from fastapi import APIRouter, Depends, Request
from fastapi.sse import EventSourceResponse

from app.auth.dependencies import AccountKey, CurrentAccount, current_account, require_client_header
from app.db import SessionDep
from app.dependencies import HttpClientDep, SettingsDep, UsageRecorder
from app.errors import ApiError, ErrorCode, ErrorDetail, error_responses
from app.functions.refresh import refresh_functions
from app.functions.schemas import (
    FunctionsRefreshDoneEvent,
    FunctionsRefreshErrorEvent,
    FunctionsRefreshEvent,
    FunctionsRefreshItemEvent,
)
from app.llm.embeddings import EmbeddingsDep
from app.llm.openrouter import api_key
from app.request_limit import within_request_limit
from app.responses import ascii_event
from app.schemas import Usage
from app.usage.service import UsageKind

router = APIRouter()


def _billed_in_all(usages: Sequence[Usage], model: str) -> Usage | None:
    """What the run billed in all, under the chat model's name, or None when nothing was
    billed."""
    if not usages:
        return None
    return Usage(
        model=model,
        prompt_tokens=sum(usage.prompt_tokens for usage in usages),
        completion_tokens=sum(usage.completion_tokens for usage in usages),
        total_tokens=sum(usage.total_tokens for usage in usages),
        # Each usage has six decimals, and adding floats puts noise below them.
        cost_cents=round(sum(usage.cost_cents for usage in usages), 6),
    )


def require_key(settings: SettingsDep) -> None:
    """The 503 of a missing key, before the stream starts: once the route's generator runs, the
    response is 200. It runs after the sign-in's check, so that a client without a sign-in learns
    nothing of the server's configuration."""
    api_key(settings)


@router.post(
    "/api/functions/refresh",
    response_class=EventSourceResponse,
    responses=error_responses("unauthorized", "forbidden", "rate_limited", "not_configured"),
    dependencies=[
        Depends(require_client_header),
        Depends(current_account),
        Depends(require_key),
        Depends(within_request_limit),
    ],
)
async def refresh_item_functions(
    request: Request,
    account: CurrentAccount,
    key: AccountKey,
    session: SessionDep,
    settings: SettingsDep,
    http_client: HttpClientDep,
    embeddings: EmbeddingsDep,
    record_usage: UsageRecorder,
) -> AsyncIterable[FunctionsRefreshEvent]:
    """Refresh the functions of the account's items, and follow the run as server-sent events.

    One call to the chat model per item, with the item's text as its embedding reads it, and
    one embedding request per item whose functions lack a vector. An item whose functions the
    model read from its current text already is skipped. The model's functions replace the
    item's, but the functions the person wrote stay, and an item edited during its call keeps
    its functions until the next refresh.

    Each event's data is a JSON object with its `type`: an `item` for each item once it is
    done, with its outcome, then one last event, the `done`, with the counts and what the run
    billed, or an `error` with the API's error body and the code `invalid_model_output`,
    `provider_error`, `provider_timeout` or `sensitive_content`, which ends the run: the items
    before it keep their new functions, and the next refresh goes on from them. The response
    is 200 once the run starts; without an OpenRouter key it is 503 `not_configured` before
    any work. A comment line keeps the connection alive every 15 seconds. Each call that the
    provider billed counts in `GET /api/usage`, under `functions` or `embedding`, in a failed
    run too, and so does each one that ended before the client left, which cancels the run.
    """
    log: dict[str, object] = request.state.log_fields
    log["model"] = settings.chat_model
    billed: list[Usage] = []

    async def record(kind: UsageKind, usage: Usage, error_code: ErrorCode | None) -> None:
        billed.append(usage)
        await record_usage(kind, usage, error_code)

    counts = {"generated": 0, "current": 0, "changed": 0}
    total = 0

    def log_run() -> None:
        log.update(item_count=total, **counts)
        log["model_call_count"] = counts["generated"] + counts["changed"]

    try:
        steps = refresh_functions(
            session,
            key,
            account.id,
            client=http_client,
            settings=settings,
            embeddings=embeddings,
            record=record,
        )
        async with aclosing(steps):
            async for step in steps:
                total = step.total
                counts[step.outcome] += 1
                yield ascii_event(
                    FunctionsRefreshItemEvent(
                        type="item",
                        index=step.index,
                        total=step.total,
                        item_id=step.item_id,
                        name=step.name,
                        outcome=step.outcome,
                        function_count=step.function_count,
                    )
                )
    except ApiError as error:
        log["error_code"] = error.code
        log_run()
        failure = FunctionsRefreshErrorEvent(
            type="error",
            error=ErrorDetail(code=error.code, message=error.message, details=error.details),
            usage=_billed_in_all(billed, settings.chat_model),
        )
        yield ascii_event(failure)
        return
    except asyncio.CancelledError:
        # The client left, or the server is stopping.
        log_run()
        log["cancelled"] = True
        raise
    log_run()
    yield ascii_event(
        FunctionsRefreshDoneEvent(
            type="done",
            total=total,
            usage=_billed_in_all(billed, settings.chat_model),
            **counts,
        )
    )
