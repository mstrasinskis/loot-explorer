"""The decluttering analysis: the account's catalog as the discovery reads it, and the
account's latest result, one row per account. Every query filters by the account."""

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.catalog.notes import read_notes
from app.catalog.service import list_items
from app.decluttering.rendering import CatalogItem, CatalogNote
from app.decluttering.schemas import DeclutteringAnalysis, DeclutteringGroup
from app.schemas import Usage, unix_ms


def catalog_item(item: models.Item) -> CatalogItem:
    """A stored item as decluttering reads it."""
    return CatalogItem(
        id=item.id,
        number=item.number,
        name=item.name,
        category=item.category,
        colors=tuple(item.colors),
        stored_in=uuid.UUID(item.stored_in) if item.stored_in else None,
        is_container=item.is_container,
        days_between_uses=item.days_between_uses,
        purchase_price=item.purchase_price,
        annual_upkeep=item.annual_upkeep,
        notes=tuple(CatalogNote(note.text, note.related_item_id) for note in item.notes),
        functions=tuple(function.text for function in item.functions),
    )


async def read_catalog(
    session: AsyncSession, account_id: uuid.UUID
) -> tuple[list[CatalogItem], list[CatalogNote]]:
    """The account's items with their notes, in the order of their IDs, and the notes about the
    person."""
    items = [catalog_item(item) for item in await list_items(session, account_id)]
    person = [
        CatalogNote(note.text, note.related_item_id)
        for note in await read_notes(session, account_id, None)
    ]
    return items, person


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
