"""Usage records: what the provider billed for an account's requests. Every query filters by
the account."""

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ApiError, ErrorCode
from app.models import UsageRecord
from app.schemas import Usage, unix_ms
from app.usage.schemas import UsageResponse, UsageTotals

UsageKind = Literal[
    "recognition",
    "embedding",
    "chat",
    "decluttering",
    "before_you_buy",
    "functions",
    "transcription",
]


async def record_usage(
    session: AsyncSession,
    account_id: uuid.UUID,
    kind: UsageKind,
    usage: Usage,
    error_code: ErrorCode | None,
) -> None:
    """Record one billed request. `error_code` is set when the request failed."""
    session.add(
        UsageRecord(
            account_id=account_id,
            created_at=datetime.now(UTC),
            kind=kind,
            model=usage.model,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            total_tokens=usage.total_tokens,
            cost_cents=usage.cost_cents,
            error_code=error_code,
        )
    )
    await session.commit()


async def with_usage[T](
    work: Awaitable[tuple[T, Usage | None]],
    record: Callable[[Usage, ErrorCode | None], Awaitable[None]],
) -> T:
    """Await `work`, a call that returns its result with what the provider billed, hand the
    usage to `record`, and return the result. A billed ApiError is recorded with its code
    before it propagates."""
    try:
        result, usage = await work
    except ApiError as error:
        if error.usage is not None:
            await record(error.usage, error.code)
        raise
    if usage is not None:
        await record(usage, None)
    return result


async def summarize_usage(session: AsyncSession, account_id: uuid.UUID) -> UsageResponse:
    """The totals of all the account's records, with those of the transcriptions apart."""
    transcription = UsageRecord.kind == "transcription"
    (
        count,
        tokens,
        cents,
        first,
        last,
        transcription_count,
        transcription_tokens,
        transcription_cents,
    ) = (
        await session.execute(
            select(
                func.count(),
                func.coalesce(func.sum(UsageRecord.total_tokens), 0),
                func.coalesce(func.sum(UsageRecord.cost_cents), 0.0),
                func.min(UsageRecord.created_at),
                func.max(UsageRecord.created_at),
                func.count().filter(transcription),
                func.coalesce(func.sum(UsageRecord.total_tokens).filter(transcription), 0),
                func.coalesce(func.sum(UsageRecord.cost_cents).filter(transcription), 0.0),
            ).where(UsageRecord.account_id == account_id)
        )
    ).one()
    return UsageResponse(
        request_count=count,
        total_tokens=tokens,
        # Each record has six decimals, and adding floats puts noise below them.
        total_cents=round(cents, 6),
        first_request_at=None if first is None else unix_ms(first),
        last_request_at=None if last is None else unix_ms(last),
        transcription=UsageTotals(
            request_count=transcription_count,
            total_tokens=transcription_tokens,
            total_cents=round(transcription_cents, 6),
        ),
    )
