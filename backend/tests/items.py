"""Helpers for tests of the item routes."""

import json
import uuid
from typing import Any

import httpx

from tests.conftest import bearer


def note(
    text: str, source: str = "recognition", related_item_id: str | None = None
) -> dict[str, Any]:
    """A note as a client sends it."""
    return {"text": text, "source": source, "relatedItemId": related_item_id}


def function(text: str, source: str = "recognition") -> dict[str, Any]:
    """A function as a client sends it."""
    return {"text": text, "source": source}


# A valid ItemInput, as the frontend's form produces it. Without functions, so that a save embeds
# only the item: a test of the functions adds its own.
ITEM: dict[str, Any] = {
    "name": "Canvas tote bag",
    "notes": [note("Natural canvas shopping tote with long handles")],
    "functions": [],
    "colors": ["beige"],
    "purchaseDate": 1_714_564_800_000,
    "purchasePrice": 12,
    "annualUpkeep": 0,
    "daysBetweenUses": 7,
    "storedIn": "",
    "isContainer": False,
    "category": "bags",
    "mark": None,
    "quantity": 1,
}


def new_id() -> str:
    return str(uuid.uuid4())


async def put_item(
    api: httpx.AsyncClient, token: str, item_id: str, item: dict[str, Any]
) -> httpx.Response:
    # json.dumps, unlike httpx, writes NaN and infinity, so the invalid cases reach the server.
    return await api.put(
        f"/api/items/{item_id}",
        content=json.dumps(item),
        headers={"Content-Type": "application/json", **bearer(token)},
    )


async def list_items(api: httpx.AsyncClient, token: str) -> list[dict[str, Any]]:
    response = await api.get("/api/items", headers=bearer(token))
    assert response.status_code == 200
    return response.json()["items"]


async def get_item(api: httpx.AsyncClient, token: str, item_id: str) -> httpx.Response:
    return await api.get(f"/api/items/{item_id}", headers=bearer(token))
