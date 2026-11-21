"""The account's catalog as the decluttering prompts read it: the items with their notes and
their functions, and the notes about the person. Every query filters by the account."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.content import OpenItem
from app.catalog.notes import read_notes
from app.catalog.service import list_items
from app.crypto import Key
from app.decluttering.rendering import CatalogItem, CatalogNote


def catalog_item(item: OpenItem) -> CatalogItem:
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
        mark=item.mark,
    )


async def read_catalog(
    session: AsyncSession, key: Key, account_id: uuid.UUID
) -> tuple[list[CatalogItem], list[CatalogNote]]:
    """The account's items with their notes, opened, in the order of their IDs, and the notes
    about the person."""
    items = [catalog_item(item) for item in await list_items(session, key, account_id)]
    person = [
        CatalogNote(note.text, note.related_item_id)
        for note in await read_notes(session, key, account_id, None)
    ]
    return items, person
