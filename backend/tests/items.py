"""Helpers for tests of the item routes."""

import json
import uuid
from typing import Any

import httpx

from tests.conftest import bearer

# A valid ItemInput, as the frontend's form produces it.
ITEM: dict[str, Any] = {
    "name": "Canvas tote bag",
    "description": "Natural canvas shopping tote with long handles",
    "longDescription": None,
    "size": "M",
    "tags": ["tote", "canvas", "shopping"],
    "color": "beige",
    "material": "canvas",
    "purchaseDate": -1,
    "purchaseDateInput": "unknown",
    "purchasePrice": 12,
    "annualUpkeep": 0,
    "annualUsageFrequency": 7,
    "usageFrequencyInput": {"mode": "stable"},
    "storedIn": "",
    "isContainer": False,
    "isPresent": False,
    "category": "bags",
    "weight": 0.3,
    "volumeEstimate": {
        "dimensionsCm": {"width": 38, "height": 42, "depth": 2},
        "compressibility": "high",
        "confidence": 0.7,
    },
    "orientation": "vertical",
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
