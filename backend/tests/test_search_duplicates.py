"""POST /api/items/duplicates on the test database, against mocked embeddings: the candidates,
the embedding request, its failures and the log line."""

import json
import logging
import math
import uuid
from collections.abc import Callable
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.config import Settings
from app.main import create_app
from app.models import Account, UsageRecord
from app.search import duplicates
from app.search.duplicates import find_candidates
from app.search.template import TEMPLATE_VERSION
from app.search.vectors import read_item_embeddings
from tests.conftest import bearer, create_account, db_session, without_accounts
from tests.helpers import (
    CLIENT_HEADERS,
    EMBEDDING_MODEL,
    EMBEDDING_USAGE,
    LOCAL_URL,
    direction,
    embeddings_body,
)
from tests.items import ITEM, new_id, put_item
from tests.vectors import KEPT_SIMILARITY, account_of

pytestmark = pytest.mark.anyio

THRESHOLD = duplicates.DUPLICATE_THRESHOLD
UPSTREAM_DOWN = httpx.Response(502, json={"error": {"code": 502, "message": "Upstream is down"}})
# The unsaved items point this way, and the stored ones at some angle from it.
TOTE = direction(1)


def alike(similarity: float) -> list[float]:
    """A unit vector whose cosine similarity to TOTE is `similarity`."""
    return direction(similarity, math.sqrt(1 - similarity**2))


def above(fraction: float) -> float:
    """A similarity `fraction` of the way from the threshold to 1, whatever the threshold."""
    return THRESHOLD + (1 - THRESHOLD) * fraction


def embed_by_name(
    vectors: dict[str, list[float]], usage: object = None
) -> Callable[[httpx.Request], httpx.Response]:
    """Embeddings that give each text the vector of its item's name."""

    def embed(request: httpx.Request) -> httpx.Response:
        texts = json.loads(request.content)["input"]
        names = [text.splitlines()[0].removeprefix("Name: ") for text in texts]
        return httpx.Response(
            200, json=embeddings_body(*(vectors[name] for name in names), usage=usage)
        )

    return embed


def unsaved(name: str, **fields: Any) -> dict[str, Any]:
    """An unsaved item of the capture review, with the other fields of ITEM."""
    item = {"key": new_id(), "name": name, "category": ITEM["category"], "colors": ITEM["colors"]}
    return item | {"notes": [note["text"] for note in ITEM["notes"]]} | fields


async def add_item(api: httpx.AsyncClient, token: str, name: str) -> str:
    item_id = new_id()
    response = await put_item(api, token, item_id, ITEM | {"name": name})
    assert response.status_code == 201
    return item_id


async def post_check(api: httpx.AsyncClient, token: str, *items: dict[str, Any]) -> httpx.Response:
    return await api.post(
        "/api/items/duplicates", json={"items": list(items)}, headers=bearer(token)
    )


async def candidates(api: httpx.AsyncClient, token: str, *items: dict[str, Any]) -> list[list[str]]:
    response = await post_check(api, token, *items)
    assert response.status_code == 200
    results = response.json()["results"]
    assert [result["key"] for result in results] == [item["key"] for item in items]
    return [result["candidates"] for result in results]


async def billed_calls(db_connection: AsyncConnection) -> list[tuple[Any, ...]]:
    result = await db_connection.execute(
        select(
            UsageRecord.kind, UsageRecord.model, UsageRecord.total_tokens, UsageRecord.error_code
        ).order_by(UsageRecord.id)
    )
    return [tuple(row) for row in result]


def check_log_fields(caplog: pytest.LogCaptureFixture) -> dict[str, Any]:
    """The fields of the request log line of the test's one check."""
    lines = [
        json.loads(record.getMessage().removeprefix("request "))
        for record in caplog.records
        if record.name == "app.main"
    ]
    [fields] = [line for line in lines if line["path"] == "/api/items/duplicates"]
    return fields


async def test_each_item_gets_up_to_three_candidates_best_first(
    api: httpx.AsyncClient, embeddings_route: respx.Route
) -> None:
    embeddings_route.mock(
        side_effect=embed_by_name(
            {
                "Canvas tote bag": TOTE,
                "Desk lamp": direction(0, 0, 1),
                "Beach tote": alike(above(0.4)),
                "Canvas tote": alike(above(0.9)),
                "Shopping bag": alike(above(0.2)),
                "Market tote": alike(above(0.6)),
            }
        )
    )
    token = await create_account(api)
    ids = {
        name: await add_item(api, token, name)
        for name in ("Beach tote", "Canvas tote", "Shopping bag", "Market tote")
    }

    found = await candidates(api, token, unsaved("Desk lamp"), unsaved("Canvas tote bag"))

    # The shopping bag is the tote's fourth.
    assert found == [[], [ids["Canvas tote"], ids["Market tote"], ids["Beach tote"]]]


async def test_an_item_below_the_threshold_is_no_candidate(
    api: httpx.AsyncClient, embeddings_route: respx.Route
) -> None:
    embeddings_route.mock(
        side_effect=embed_by_name({"Canvas tote bag": TOTE, "Beach tote": alike(THRESHOLD - 0.02)})
    )
    token = await create_account(api)
    await add_item(api, token, "Beach tote")

    assert await candidates(api, token, unsaved("Canvas tote bag")) == [[]]


async def test_an_item_exactly_at_the_threshold_is_a_candidate(
    api: httpx.AsyncClient, embeddings_route: respx.Route, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Identical vectors are the pair whose similarity numpy computes exactly.
    monkeypatch.setattr(duplicates, "DUPLICATE_THRESHOLD", 1.0)
    embeddings_route.mock(
        side_effect=embed_by_name(
            {"Canvas tote bag": TOTE, "Canvas tote": TOTE, "Beach tote": alike(0.999)}
        )
    )
    token = await create_account(api)
    same = await add_item(api, token, "Canvas tote")
    await add_item(api, token, "Beach tote")

    assert await candidates(api, token, unsaved("Canvas tote bag")) == [[same]]


async def test_the_candidates_carry_their_similarities(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    embeddings_route.mock(
        side_effect=embed_by_name(
            {"Canvas tote": alike(0.9), "Beach tote": alike(0.6), "Desk lamp": direction(0, 0, 1)}
        )
    )
    token = await create_account(api)
    canvas = await add_item(api, token, "Canvas tote")
    beach = await add_item(api, token, "Beach tote")
    await add_item(api, token, "Desk lamp")

    account = await account_of(db_connection, token)
    async with db_session(db_connection) as session:
        stored = await read_item_embeddings(session, account.id, EMBEDDING_MODEL)
    found = find_candidates(stored, TOTE, 0.5)

    assert found == [
        (uuid.UUID(canvas), pytest.approx(0.9, abs=KEPT_SIMILARITY)),
        (uuid.UUID(beach), pytest.approx(0.6, abs=KEPT_SIMILARITY)),
    ]


async def test_another_accounts_items_are_never_candidates(
    api: httpx.AsyncClient, embeddings_route: respx.Route
) -> None:
    embeddings_route.mock(
        side_effect=embed_by_name(
            {"Canvas tote bag": TOTE, "Canvas tote": alike(above(0.5)), "Twin tote": TOTE}
        )
    )
    token, other = await create_account(api), await create_account(api)
    mine = await add_item(api, token, "Canvas tote")
    await add_item(api, other, "Twin tote")

    assert await candidates(api, token, unsaved("Canvas tote bag")) == [[mine]]


async def test_the_check_embeds_the_items_as_documents_in_one_billed_request(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    token = await create_account(api)
    embeddings_route.mock(
        side_effect=embed_by_name(
            {"Canvas tote bag": TOTE, "Desk lamp": direction(0, 1)}, usage=EMBEDDING_USAGE
        )
    )
    lamp = unsaved(
        "Desk lamp",
        category="home",
        colors=["black", "silver"],
        notes=["An adjustable  desk\nlamp ", "Made of metal"],
    )

    response = await post_check(api, token, unsaved("Canvas tote bag"), lamp)

    assert response.status_code == 200
    assert response.json()["usage"] == {
        "model": EMBEDDING_MODEL,
        "promptTokens": 12,
        "completionTokens": 0,
        "totalTokens": 12,
        "costCents": 0.000024,
    }
    assert embeddings_route.call_count == 1
    assert json.loads(embeddings_route.calls.last.request.content) == {
        "model": EMBEDDING_MODEL,
        "input": [
            "Name: Canvas tote bag\n"
            "Category: Bags & Luggage\n"
            "Color: beige\n"
            "Note: Natural canvas shopping tote with long handles",
            "Name: Desk lamp\n"
            "Category: Home\n"
            "Color: black, silver\n"
            "Note: An adjustable desk lamp\n"
            "Note: Made of metal",
        ],
        "input_type": "document",
    }
    assert await billed_calls(db_connection) == [("embedding", EMBEDDING_MODEL, 12, None)]


@pytest.mark.parametrize(
    ("reply", "status", "code", "billed"),
    [
        (UPSTREAM_DOWN, 502, "provider_error", False),
        (httpx.ConnectError("refused"), 502, "provider_error", False),
        (httpx.ReadTimeout("slow"), 504, "provider_timeout", False),
        # A vector too many
        (
            httpx.Response(200, json=embeddings_body(TOTE, TOTE, usage=EMBEDDING_USAGE)),
            502,
            "provider_error",
            True,
        ),
    ],
    ids=["server-error", "connection", "timeout", "wrong-count"],
)
async def test_a_failed_embedding_request_fails_the_check_with_its_code(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    reply: httpx.Response | Exception,
    status: int,
    code: str,
    billed: bool,
) -> None:
    token = await create_account(api)
    embeddings_route.mock(side_effect=[reply])

    response = await post_check(api, token, unsaved("Canvas tote bag"))

    assert response.status_code == status
    body = response.json()
    assert body["error"]["code"] == code
    if billed:
        assert body["usage"] == {
            "model": EMBEDDING_MODEL,
            "promptTokens": 12,
            "completionTokens": 0,
            "totalTokens": 12,
            "costCents": 0.000024,
        }
        assert await billed_calls(db_connection) == [("embedding", EMBEDDING_MODEL, 12, code)]
    else:
        assert body["usage"] is None
        assert await billed_calls(db_connection) == []


def test_without_a_key_the_check_is_not_configured_and_calls_nobody(
    make_settings: Callable[..., Settings],
) -> None:
    # The check fails before its first query, so this app needs no database.
    app = without_accounts(create_app(make_settings(openrouter_api_key=None)))

    # With no route mocked, any request would fail the test.
    with TestClient(app, base_url=LOCAL_URL) as client, respx.mock:
        response = client.post(
            "/api/items/duplicates",
            json={"items": [unsaved("Canvas tote bag")]},
            headers=CLIENT_HEADERS,
        )

    assert response.status_code == 503
    assert response.json()["error"] == {
        "code": "not_configured",
        "message": "OPENROUTER_API_KEY is not set.",
        "details": None,
    }


def items_with(**fields: Any) -> dict[str, Any]:
    return {"items": [unsaved("Canvas tote bag") | fields]}


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"items": []}, "too_short"),
        ({"items": [unsaved(f"Tote {number}") for number in range(101)]}, "too_long"),
        ({}, "missing"),
        (items_with() | {"limit": 3}, "extra_forbidden"),
        (items_with(size="M"), "extra_forbidden"),
        (
            {"items": [{key: value for key, value in unsaved("Tote").items() if key != "notes"}]},
            "missing",
        ),
        (items_with(key=5), "string_type"),
        (items_with(name="n" * 201), "string_too_long"),
        (items_with(name="a\x00b"), "nul_character"),
        (items_with(category="gadgets"), "literal_error"),
        (items_with(notes=["note"] * 31), "too_long"),
        (items_with(notes=[" "]), "blank_note"),
        ({"items": [unsaved("Tote", key="same"), unsaved("Bag", key="same")]}, "duplicate_key"),
    ],
    ids=[
        "no-items",
        "too-many-items",
        "missing",
        "unknown-field",
        "unknown-item-field",
        "missing-item-field",
        "number-key",
        "name-too-long",
        "nul",
        "unknown-category",
        "too-many-notes",
        "blank-note",
        "same-key",
    ],
)
async def test_a_bad_body_is_rejected_before_any_model_call(
    api: httpx.AsyncClient, embeddings_route: respx.Route, body: dict[str, Any], code: str
) -> None:
    token = await create_account(api)

    response = await api.post("/api/items/duplicates", json=body, headers=bearer(token))

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"
    assert [detail["code"] for detail in response.json()["error"]["details"]] == [code]
    assert embeddings_route.call_count == 0


async def test_a_hundred_items_are_checked_in_one_request(
    api: httpx.AsyncClient, embeddings_route: respx.Route
) -> None:
    token = await create_account(api)
    items = [unsaved(f"Tote {number}") for number in range(100)]

    assert await candidates(api, token, *items) == [[]] * 100
    assert embeddings_route.call_count == 1


async def test_the_log_line_has_counts_but_no_item_field(
    api: httpx.AsyncClient, embeddings_route: respx.Route, caplog: pytest.LogCaptureFixture
) -> None:
    embeddings_route.mock(
        side_effect=embed_by_name(
            {"Canvas tote bag": TOTE, "Desk lamp": direction(0, 1), "Canvas tote": TOTE}
        )
    )
    token = await create_account(api)
    await add_item(api, token, "Canvas tote")

    with caplog.at_level(logging.INFO):
        await candidates(api, token, unsaved("Canvas tote bag"), unsaved("Desk lamp"))

    fields = check_log_fields(caplog)
    assert (fields["item_count"], fields["candidate_count"]) == (2, 1)
    for text in ("Canvas tote", "Desk lamp", ITEM["notes"][0]["text"]):
        assert text not in caplog.text


async def test_a_record_that_cannot_be_written_keeps_the_result(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    account_id = await db_connection.scalar(select(Account.id))

    async def delete_the_account(request: httpx.Request) -> httpx.Response:
        # The record then violates its foreign key.
        await db_connection.execute(delete(Account).where(Account.id == account_id))
        return httpx.Response(200, json=embeddings_body(TOTE, usage=EMBEDDING_USAGE))

    embeddings_route.mock(side_effect=delete_the_account)

    with caplog.at_level(logging.INFO):
        found = await candidates(api, token, unsaved("Canvas tote bag"))

    assert found == [[]]
    assert check_log_fields(caplog)["usage_record_error"] == "IntegrityError"
    assert await billed_calls(db_connection) == []


def test_the_threshold_is_for_the_current_template() -> None:
    # A template change makes the threshold stale, so it must be calibrated again (docs/backlog.md).
    assert duplicates.THRESHOLD_TEMPLATE_VERSION == TEMPLATE_VERSION
