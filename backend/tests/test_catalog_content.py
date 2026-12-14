"""The content of an item in its rows: app/catalog/content.py."""

import copy
import io
import json
import uuid
from typing import Any

import httpx
import pytest
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.catalog.content import ItemContent, StoredFunction, dump_content, load_content
from app.models import Item, Note
from tests.conftest import bearer, create_account
from tests.items import ITEM, function, new_id, note, put_item
from tests.vectors import account_of, stored_contents

pytestmark = pytest.mark.anyio

JPEG_START = b"\xff\xd8"

CONTENT = ItemContent(
    name="Electric kettle",
    colors=["white", "black"],
    category="kitchen",
    purchase_date=1_714_564_800_000,
    purchase_price=39.5,
    annual_upkeep=0.0,
    days_between_uses=1.0,
    is_container=False,
    mark="loved",
    quantity=2,
    functions=[
        StoredFunction("boils water", "refresh", 1_792_000_000_000, bytes(range(32))),
        StoredFunction("keeps water hot", "user", 1_792_000_000_001),
    ],
)


def test_the_content_loads_as_it_was_dumped_as_json() -> None:
    payload = json.loads(json.dumps(dump_content(CONTENT)))
    kept = copy.deepcopy(payload)

    assert payload["functions"][0]["source_hash"] == bytes(range(32)).hex()
    assert load_content(payload) == CONTENT
    assert payload == kept


def test_a_payload_stored_before_the_mark_and_the_quantity_loads_as_one_without_a_mark() -> None:
    value: dict[str, Any] = {
        "name": "Electric kettle",
        "colors": ["white"],
        "category": "kitchen",
        "purchase_date": 1_714_564_800_000,
        "purchase_price": 39.5,
        "annual_upkeep": 0.0,
        "days_between_uses": 1.0,
        "is_container": False,
        "functions": [],
    }

    assert load_content(value) == ItemContent(**value, mark=None, quantity=1)


async def test_the_rows_hold_the_items_content(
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

    assert row.payload["name"] == "Electric kettle"
    assert note_text == "Descaled in May"
    assert row.thumbnail.startswith(JPEG_START)
    account = await account_of(db_connection, token)
    content = (await stored_contents(db_connection, account))[uuid.UUID(item_id)]
    assert (content.name, [f.text for f in content.functions]) == (
        "Electric kettle",
        ["boils water"],
    )
