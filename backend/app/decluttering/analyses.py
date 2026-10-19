"""The decluttering analysis: the account's latest result of the discovery, one row per
account. Every query filters by the account."""

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.decluttering.schemas import DeclutteringAnalysis, DeclutteringGroup
from app.schemas import Usage, unix_ms


async def read_analysis(
    session: AsyncSession, account_id: uuid.UUID
) -> models.DeclutteringAnalysis | None:
    return await session.get(models.DeclutteringAnalysis, account_id)


async def save_analysis(
    session: AsyncSession,
    account_id: uuid.UUID,
    model: str,
    groups: Sequence[DeclutteringGroup],
    now: datetime,
    item_ids: Sequence[uuid.UUID] | None,
    usage: Usage | None,
) -> None:
    """Make the account's analysis the given one, in place of the last, with the items the run
    looked at, or None for the whole catalog, and what the run billed. The caller commits."""
    rendered = [group.model_dump(mode="json") for group in groups]
    chosen = None if item_ids is None else [str(item_id) for item_id in item_ids]
    billed = None if usage is None else usage.model_dump(mode="json")
    stored = await session.get(models.DeclutteringAnalysis, account_id)
    if stored is None:
        session.add(
            models.DeclutteringAnalysis(
                account_id=account_id,
                created_at=now,
                model=model,
                groups=rendered,
                item_ids=chosen,
                usage=billed,
            )
        )
    else:
        stored.created_at = now
        stored.model = model
        stored.groups = rendered
        stored.item_ids = chosen
        stored.usage = billed
    await session.flush()


def analysis_response(stored: models.DeclutteringAnalysis) -> DeclutteringAnalysis:
    return DeclutteringAnalysis(
        created_at=unix_ms(stored.created_at),
        model=stored.model,
        item_ids=None
        if stored.item_ids is None
        else [uuid.UUID(item_id) for item_id in stored.item_ids],
        groups=[DeclutteringGroup.model_validate(group) for group in stored.groups],
        usage=None if stored.usage is None else Usage.model_validate(stored.usage),
    )
