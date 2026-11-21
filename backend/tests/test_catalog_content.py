"""The content of an item, sealed in its rows: app/catalog/content.py."""

import io
import os
import uuid

import httpx
import pytest
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.catalog.content import (
    ItemContent,
    StoredFunction,
    open_content,
    open_thumbnail,
    seal_content,
    seal_thumbnail,
)
from app.crypto import KEY_BYTES, Key, SealError, place, seal_json
from app.models import Item, Note
from tests.conftest import bearer, create_account
from tests.items import ITEM, function, new_id, note, put_item
from tests.vectors import keyed_account, stored_contents

pytestmark = pytest.mark.anyio

KEY = Key(os.urandom(KEY_BYTES))
ITEM_ID = uuid.uuid4()
JPEG_START = b"\xff\xd8"

CONTENT = ItemContent(
    name="Electric kettle",
    colors=["white", "black"],
    category="kitchen",
    purchase_date=-1,
    purchase_price=39.5,
    annual_upkeep=0.0,
    days_between_uses=1.0,
    is_container=False,
    mark="loved",
    functions=[
        StoredFunction("boils water", "refresh", 1_792_000_000_000, bytes(range(32))),
        StoredFunction("keeps water hot", "user", 1_792_000_000_001),
    ],
)


def test_the_content_opens_as_it_was_sealed() -> None:
    assert open_content(KEY, ITEM_ID, seal_content(KEY, ITEM_ID, CONTENT)) == CONTENT


def test_a_payload_sealed_before_the_mark_opens_without_one() -> None:
    value = {
        "name": "Electric kettle",
        "colors": ["white"],
        "category": "kitchen",
        "purchase_date": -1,
        "purchase_price": 39.5,
        "annual_upkeep": 0.0,
        "days_between_uses": 1.0,
        "is_container": False,
        "functions": [],
    }
    payload = seal_json(KEY, value, place("items", "payload", ITEM_ID))

    assert open_content(KEY, ITEM_ID, payload) == ItemContent(**value, mark=None)


def test_the_content_opens_only_with_its_key_in_its_item_and_column() -> None:
    sealed = seal_content(KEY, ITEM_ID, CONTENT)

    with pytest.raises(SealError):
        open_content(Key(os.urandom(KEY_BYTES)), ITEM_ID, sealed)
    # Copied into another row, it does not open either,
    with pytest.raises(SealError):
        open_content(KEY, uuid.uuid4(), sealed)
    # nor in the column of the thumbnail.
    with pytest.raises(SealError):
        open_thumbnail(KEY, ITEM_ID, sealed)


def test_a_thumbnail_opens_as_it_was_sealed() -> None:
    assert open_thumbnail(KEY, ITEM_ID, seal_thumbnail(KEY, ITEM_ID, JPEG_START)) == JPEG_START
    assert open_thumbnail(KEY, ITEM_ID, None) is None


async def test_the_rows_hold_the_items_content_only_sealed(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    item_id = new_id()
    item = ITEM | {
        "name": "Electric kettle",
        "notes": [note("Descaled in May", "user")],
        "functions": [function("boils water")],
    }
    assert (await put_item(api, token, item_id, item)).status_code == 201
    photo = io.BytesIO()
    Image.new("RGB", (4, 4), "teal").save(photo, "JPEG")
    files = {"image": ("photo", photo.getvalue(), "image/jpeg")}
    response = await api.put(f"/api/items/{item_id}/photo", files=files, headers=bearer(token))
    assert response.status_code == 200

    row = (
        await db_connection.execute(
            select(Item.payload, Item.thumbnail).where(Item.id == uuid.UUID(item_id))
        )
    ).one()
    [note_text] = await db_connection.scalars(
        select(Note.text).where(Note.item_id == uuid.UUID(item_id))
    )

    for plain in (b"kettle", b"boils water", b"Descaled"):
        assert plain not in row.payload
        assert plain not in note_text
    assert not row.thumbnail.startswith(JPEG_START)
    account = await keyed_account(db_connection, token)
    content = (await stored_contents(db_connection, account))[uuid.UUID(item_id)]
    assert (content.name, [f.text for f in content.functions]) == (
        "Electric kettle",
        ["boils water"],
    )
    thumbnail = open_thumbnail(account.key, uuid.UUID(item_id), row.thumbnail)
    assert thumbnail is not None and thumbnail.startswith(JPEG_START)
