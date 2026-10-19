"""POST and GET /api/decluttering/analysis on the test database, against a mocked OpenRouter: the
request the discovery sends, the stored result, a run on chosen items, the usage records, the
error codes, the account scope, and the catalog that is too small for a call."""

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.config import Settings
from app.decluttering.discovery import OUTPUT_SCHEMA_NAME
from app.decluttering.prompts import DISCOVERY_PROMPT
from app.main import create_app
from app.models import UsageRecord
from tests.conftest import bearer, create_account, without_accounts
from tests.helpers import CHAT_MODEL, CLIENT_HEADERS, OPENROUTER_URL, USAGE, completion
from tests.items import ITEM, function, new_id, note, put_item

pytestmark = pytest.mark.anyio

PATH = "/api/decluttering/analysis"
NAMES = ["Gray weekender duffel", "Olive roll-top backpack", "Navy hard-shell suitcase"]
PURPOSE = {"text": "weekend trips", "inferred": False}
BILLED = {
    "model": CHAT_MODEL,
    "promptTokens": 1850,
    "completionTokens": 420,
    "totalTokens": 2270,
    "costCents": 0.0321,
}


def group(*indexes: int, title: str = "Two bags for the same trips") -> dict[str, Any]:
    return {
        "title": title,
        "purposes": [PURPOSE],
        "why": "Both pack for two nights away.",
        "item_indexes": list(indexes),
    }


def answer_with(groups: list[dict[str, Any]], *, usage: object = USAGE) -> respx.Route:
    body = completion({"groups": groups}, usage=usage)
    return respx.post(OPENROUTER_URL).mock(return_value=httpx.Response(200, json=body))


async def fill_catalog(api: httpx.AsyncClient, token: str) -> list[str]:
    """Three items, returned in the order of their IDs, and a note about the person."""
    ids = sorted(new_id() for _ in NAMES)
    for item_id, name in zip(ids, NAMES, strict=True):
        item = {
            **ITEM,
            "name": name,
            "notes": [note(f"Packs for a weekend: {name}.")],
            "functions": [function("packs for a weekend")],
        }
        assert (await put_item(api, token, item_id, item)).status_code == 201
    profile = {"notes": [note("I travel by train most weekends.", "user")]}
    assert (await api.put("/api/profile", json=profile, headers=bearer(token))).status_code == 200
    return ids


def problems(response: httpx.Response) -> list[tuple[str, str]]:
    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "invalid_request"
    return [(problem["field"], problem["code"]) for problem in response.json()["error"]["details"]]


async def usage_rows(db_connection: AsyncConnection) -> list[tuple[str, str, int, str | None]]:
    rows = await db_connection.execute(
        select(
            UsageRecord.kind, UsageRecord.model, UsageRecord.total_tokens, UsageRecord.error_code
        )
        .where(UsageRecord.kind == "decluttering")
        .order_by(UsageRecord.id)
    )
    return [tuple(row) for row in rows]


async def test_a_run_sends_the_catalog_stores_the_groups_and_records_the_usage(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    ids = await fill_catalog(api, token)

    with respx.mock:
        route = answer_with([group(1, 2), group(5, 1, title="A group with an unknown item")])
        response = await api.post(PATH, headers=bearer(token))

    assert response.status_code == 200
    body = response.json()
    assert body["groups"] == [
        {
            "title": "Two bags for the same trips",
            "purposes": [PURPOSE],
            "why": "Both pack for two nights away.",
            "itemIds": [ids[0], ids[1]],
        }
    ]
    assert (body["model"], body["usage"], body["itemIds"]) == (CHAT_MODEL, BILLED, None)
    assert isinstance(body["createdAt"], int)
    sent = json.loads(route.calls[0].request.content)
    assert sent["model"] == CHAT_MODEL
    assert sent["response_format"]["json_schema"]["name"] == OUTPUT_SCHEMA_NAME
    assert sent["messages"][0] == {"role": "system", "content": DISCOVERY_PROMPT}
    catalog = sent["messages"][1]["content"]
    for number, name in enumerate(NAMES, 1):
        assert (
            f"\n{number}. {name} (bags; beige; used weekly)\n   Functions: packs for a weekend\n"
            f"   - Packs for a weekend: {name}.\n"
        ) in catalog
    assert "# About the person\n\n- I travel by train most weekends.\n" in catalog
    assert "# In a trial\n\nNone.\n" in catalog
    # The stored analysis is the run's, with what the run billed.
    stored = await api.get(PATH, headers=bearer(token))
    assert stored.status_code == 200
    assert stored.json() == body
    assert await usage_rows(db_connection) == [("decluttering", CHAT_MODEL, 2270, None)]


async def test_a_run_on_chosen_items_sends_them_alone_and_keeps_which(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    ids = await fill_catalog(api, token)
    chosen = [ids[2], ids[0]]

    with respx.mock:
        route = answer_with([group(1, 2)])
        response = await api.post(PATH, json={"itemIds": chosen}, headers=bearer(token))

    assert response.status_code == 200
    body = response.json()
    # The answer's numbers count the chosen items, in the order of their IDs
    assert body["groups"][0]["itemIds"] == [ids[0], ids[2]]
    assert body["itemIds"] == chosen
    catalog = json.loads(route.calls[0].request.content)["messages"][1]["content"]
    assert (
        "The person chose these 2 items of their 3 for this run. "
        "The rest of the catalog is not shown.\n\n# Items\n\n"
    ) in catalog
    assert f"\n1. {NAMES[0]} (" in catalog
    assert f"\n2. {NAMES[2]} (" in catalog
    assert NAMES[1] not in catalog
    stored = (await api.get(PATH, headers=bearer(token))).json()
    assert stored["itemIds"] == chosen
    assert await usage_rows(db_connection) == [("decluttering", CHAT_MODEL, 2270, None)]


async def test_the_chosen_items_must_be_the_accounts_own(api: httpx.AsyncClient) -> None:
    token, other = await create_account(api), await create_account(api)
    ids = await fill_catalog(api, token)
    foreign = new_id()
    assert (await put_item(api, other, foreign, ITEM)).status_code == 201

    with respx.mock:
        route = answer_with([group(1, 2)])
        response = await api.post(
            PATH, json={"itemIds": [ids[0], foreign, new_id()]}, headers=bearer(token)
        )

    assert problems(response) == [("body.itemIds", "unknown_item")]
    assert response.json()["error"]["details"][0]["message"] == (
        "2 of the items are not in the catalog"
    )
    assert route.call_count == 0
    assert (await api.get(PATH, headers=bearer(token))).status_code == 404


async def test_the_chosen_items_are_at_least_two_and_each_once(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    ids = await fill_catalog(api, token)

    with respx.mock:
        route = answer_with([group(1, 2)])
        one = await api.post(PATH, json={"itemIds": ids[:1]}, headers=bearer(token))
        twice = await api.post(PATH, json={"itemIds": [ids[0], ids[0]]}, headers=bearer(token))

    assert problems(one) == [("body.itemIds", "too_short")]
    assert problems(twice) == [("body.itemIds", "repeated_item")]
    assert route.call_count == 0


async def test_a_run_replaces_the_last_analysis(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)
    with respx.mock:
        answer_with([group(1, 2)])
        first = (await api.post(PATH, headers=bearer(token))).json()

    with respx.mock:
        answer_with([])
        second = (await api.post(PATH, headers=bearer(token))).json()

    assert second["groups"] == []
    assert second["createdAt"] >= first["createdAt"]
    stored = (await api.get(PATH, headers=bearer(token))).json()
    assert stored == second


async def test_an_account_without_an_analysis_gets_not_found(api: httpx.AsyncClient) -> None:
    token = await create_account(api)

    response = await api.get(PATH, headers=bearer(token))

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "not_found",
            "message": "The account has no analysis yet.",
            "details": None,
        },
        "usage": None,
    }


async def test_an_analysis_is_the_accounts_own(api: httpx.AsyncClient) -> None:
    token, other = await create_account(api), await create_account(api)
    await fill_catalog(api, token)
    with respx.mock:
        answer_with([group(1, 2)])
        assert (await api.post(PATH, headers=bearer(token))).status_code == 200

    assert (await api.get(PATH, headers=bearer(other))).status_code == 404


async def test_a_catalog_too_small_for_a_group_gets_an_empty_analysis_without_a_call(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    assert (await put_item(api, token, new_id(), ITEM)).status_code == 201

    with respx.mock:
        route = answer_with([group(1, 1)])
        response = await api.post(PATH, headers=bearer(token))

    assert response.status_code == 200
    assert (response.json()["groups"], response.json()["usage"]) == ([], None)
    assert route.call_count == 0
    stored = (await api.get(PATH, headers=bearer(token))).json()
    assert (stored["groups"], stored["usage"]) == ([], None)
    assert await usage_rows(db_connection) == []


async def test_a_bad_answer_fails_with_its_code_and_records_the_usage(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)

    with respx.mock:
        body = completion("not JSON", usage=USAGE)
        respx.post(OPENROUTER_URL).mock(return_value=httpx.Response(200, json=body))
        response = await api.post(PATH, headers=bearer(token))

    assert response.status_code == 502
    assert response.json() == {
        "error": {
            "code": "invalid_model_output",
            "message": "The model output is not valid JSON.",
            "details": None,
        },
        "usage": BILLED,
    }
    assert await usage_rows(db_connection) == [
        ("decluttering", CHAT_MODEL, 2270, "invalid_model_output")
    ]
    # A failed run leaves the account without an analysis.
    assert (await api.get(PATH, headers=bearer(token))).status_code == 404


async def test_a_failed_request_is_a_provider_error_without_a_record(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    await fill_catalog(api, token)

    with respx.mock:
        respx.post(OPENROUTER_URL).mock(
            return_value=httpx.Response(502, json={"error": {"message": "Upstream is down"}})
        )
        response = await api.post(PATH, headers=bearer(token))

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "provider_error"
    assert response.json()["usage"] is None
    assert await usage_rows(db_connection) == []


def test_without_a_key_the_analysis_is_not_configured_and_calls_nobody(
    make_settings: Callable[..., Settings],
) -> None:
    # The route fails before its first query, so this app needs no database.
    app = without_accounts(create_app(make_settings(openrouter_api_key=None)))

    # With no route mocked, any request would fail the test.
    with TestClient(app) as client, respx.mock:
        response = client.post(PATH, headers=CLIENT_HEADERS)

    assert response.status_code == 503
    assert response.json()["error"] == {
        "code": "not_configured",
        "message": "OPENROUTER_API_KEY is not set.",
        "details": None,
    }
