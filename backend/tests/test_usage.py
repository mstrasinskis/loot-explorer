"""Usage records: what POST /api/recognize, its privacy check and POST /api/transcribe record,
and the totals of GET /api/usage."""

import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
import respx
from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.accounts.tokens import hash_token
from app.models import Account, UsageRecord
from app.schemas import unix_ms
from tests.conftest import bearer, create_account
from tests.helpers import (
    ITEM_OUTPUT,
    OPENROUTER_URL,
    PNG_BYTES,
    PRIVACY_MODEL,
    RECOGNITION_MODEL,
    TRANSCRIPTION_MODEL,
    TRANSCRIPTIONS_URL,
    WEBM_BYTES,
    completion,
    model_output,
    privacy_check,
    transcription,
)

pytestmark = pytest.mark.anyio

NO_TRANSCRIPTIONS = {"requestCount": 0, "totalTokens": 0, "totalCents": 0}
NO_PRIVACY_CHECKS = {"requestCount": 0, "totalTokens": 0, "totalCents": 0}
NO_USAGE = {
    "requestCount": 0,
    "totalTokens": 0,
    "totalCents": 0,
    "firstRequestAt": None,
    "lastRequestAt": None,
    "transcription": NO_TRANSCRIPTIONS,
    "privacy": NO_PRIVACY_CHECKS,
}
MODEL_OF_KIND = {"transcription": TRANSCRIPTION_MODEL, "privacy": PRIVACY_MODEL}


async def post_photo(api: httpx.AsyncClient, token: str) -> httpx.Response:
    return await api.post(
        "/api/recognize", files={"image": ("photo", PNG_BYTES, "image/png")}, headers=bearer(token)
    )


async def recognize(
    api: httpx.AsyncClient, token: str, body: dict[str, Any], status: int = 200
) -> httpx.Response:
    """Send a photo to POST /api/recognize, whose privacy check accepts it, and let OpenRouter
    answer the recognition with `body`."""
    with respx.mock:
        privacy_check()
        respx.post(OPENROUTER_URL).mock(return_value=httpx.Response(status, json=body))
        return await post_photo(api, token)


async def read_usage(api: httpx.AsyncClient, token: str) -> dict[str, Any]:
    response = await api.get("/api/usage", headers=bearer(token))
    assert response.status_code == 200
    return response.json()


async def account_id_of(db_connection: AsyncConnection, token: str) -> uuid.UUID:
    account_id = await db_connection.scalar(
        select(Account.id).where(Account.token_hash == hash_token(token))
    )
    assert account_id is not None
    return account_id


async def usage_records(db_connection: AsyncConnection) -> list[dict[str, Any]]:
    """The stored records without their IDs, because the identity is not rolled back with the
    test."""
    result = await db_connection.execute(select(UsageRecord.__table__).order_by(UsageRecord.id))
    return [{key: value for key, value in row.items() if key != "id"} for row in result.mappings()]


def usage_row(
    account_id: uuid.UUID,
    created_at: datetime,
    total_tokens: int,
    cost_cents: float,
    error_code: str | None = None,
    *,
    kind: str = "recognition",
) -> dict[str, Any]:
    return {
        "account_id": account_id,
        "created_at": created_at,
        "kind": kind,
        "model": MODEL_OF_KIND.get(kind, RECOGNITION_MODEL),
        "prompt_tokens": total_tokens,
        "completion_tokens": 0,
        "total_tokens": total_tokens,
        "cost_cents": cost_cents,
        "error_code": error_code,
    }


def recognize_log_fields(caplog: pytest.LogCaptureFixture) -> dict[str, Any]:
    """The fields of the request log line of the test's one POST /api/recognize."""
    lines = [
        json.loads(record.getMessage().removeprefix("request "))
        for record in caplog.records
        if record.name == "app.main"
    ]
    [fields] = [line for line in lines if line["path"] == "/api/recognize"]
    return fields


async def test_new_account_has_no_usage(api: httpx.AsyncClient) -> None:
    token = await create_account(api)

    assert await read_usage(api, token) == NO_USAGE


async def test_recognition_records_what_the_provider_billed(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token, other = await create_account(api), await create_account(api)

    before = datetime.now(UTC)
    response = await recognize(api, token, completion(model_output(ITEM_OUTPUT)))
    after = datetime.now(UTC)

    assert response.status_code == 200
    check, record = await usage_records(db_connection)
    checked_at, created_at = check.pop("created_at"), record.pop("created_at")
    assert before <= checked_at <= created_at <= after
    assert check == {
        "account_id": await account_id_of(db_connection, token),
        "kind": "privacy",
        "model": PRIVACY_MODEL,
        "prompt_tokens": 1300,
        "completion_tokens": 40,
        "total_tokens": 1340,
        "cost_cents": 0.009,
        "error_code": None,
    }
    assert record == {
        "account_id": await account_id_of(db_connection, token),
        "kind": "recognition",
        "model": RECOGNITION_MODEL,
        "prompt_tokens": 1850,
        "completion_tokens": 420,
        "total_tokens": 2270,
        "cost_cents": 0.0321,
        "error_code": None,
    }
    assert await read_usage(api, token) == {
        "requestCount": 2,
        "totalTokens": 3610,
        "totalCents": 0.0411,
        "firstRequestAt": unix_ms(checked_at),
        "lastRequestAt": unix_ms(created_at),
        "transcription": NO_TRANSCRIPTIONS,
        "privacy": {"requestCount": 1, "totalTokens": 1340, "totalCents": 0.009},
    }
    assert await read_usage(api, other) == NO_USAGE


async def test_billed_failure_is_recorded_with_its_error_code(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    body = completion(model_output({**ITEM_OUTPUT, "box_2d": [120, 80, 640]}))

    response = await recognize(api, token, body)

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "invalid_model_output"
    check, record = await usage_records(db_connection)
    assert (check["kind"], check["error_code"]) == ("privacy", None)
    assert (record["kind"], record["error_code"]) == ("recognition", "invalid_model_output")
    assert record["total_tokens"] == 2270
    assert (await read_usage(api, token))["requestCount"] == 2


@pytest.mark.parametrize(
    ("body", "upstream_status", "status"),
    [
        (completion(model_output(ITEM_OUTPUT), usage=None), 200, 200),
        ({"error": {"code": 500, "message": "Upstream is down"}}, 500, 502),
    ],
    ids=["success", "provider_error"],
)
async def test_request_without_usage_is_not_recorded(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    caplog: pytest.LogCaptureFixture,
    body: dict[str, Any],
    upstream_status: int,
    status: int,
) -> None:
    token = await create_account(api)

    with caplog.at_level(logging.INFO, logger="app"):
        response = await recognize(api, token, body, upstream_status)

    assert response.status_code == status
    assert response.json()["usage"] is None
    # Only the privacy check's
    assert [record["kind"] for record in await usage_records(db_connection)] == ["privacy"]
    assert "usage_record_error" not in recognize_log_fields(caplog)
    assert (await read_usage(api, token))["requestCount"] == 1


async def test_usage_sums_the_accounts_records(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token, other = await create_account(api), await create_account(api)
    account_id = await account_id_of(db_connection, token)
    first = datetime(2026, 9, 1, 8, tzinfo=UTC)
    last = datetime(2026, 9, 3, 18, tzinfo=UTC)
    # Inserted out of time order, so that the first and last records by ID are not the first
    # and last requests.
    await db_connection.execute(
        insert(UsageRecord.__table__),
        [
            usage_row(account_id, last, 100, 0.1),
            usage_row(account_id, first, 200, 0.2, "invalid_model_output"),
            usage_row(account_id, datetime(2026, 9, 2, tzinfo=UTC), 300, 0.0),
            usage_row(
                await account_id_of(db_connection, other),
                datetime(2026, 8, 1, tzinfo=UTC),
                5000,
                9.0,
            ),
        ],
    )

    assert await read_usage(api, token) == {
        "requestCount": 3,
        "totalTokens": 600,
        # The sum of the doubles is 0.30000000000000004.
        "totalCents": 0.3,
        "firstRequestAt": unix_ms(first),
        "lastRequestAt": unix_ms(last),
        "transcription": NO_TRANSCRIPTIONS,
        "privacy": NO_PRIVACY_CHECKS,
    }


async def test_transcription_records_what_the_provider_billed(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)

    with respx.mock:
        respx.post(TRANSCRIPTIONS_URL).mock(
            return_value=httpx.Response(200, json=transcription("Hello"))
        )
        response = await api.post(
            "/api/transcribe",
            files={"audio": ("recording", WEBM_BYTES, "audio/webm")},
            headers=bearer(token),
        )

    assert response.status_code == 200
    [record] = await usage_records(db_connection)
    del record["created_at"]
    assert record == {
        "account_id": await account_id_of(db_connection, token),
        "kind": "transcription",
        "model": TRANSCRIPTION_MODEL,
        "prompt_tokens": 70,
        "completion_tokens": 12,
        "total_tokens": 82,
        "cost_cents": 0.0148,
        "error_code": None,
    }
    usage = await read_usage(api, token)
    assert (usage["requestCount"], usage["totalTokens"], usage["totalCents"]) == (1, 82, 0.0148)
    assert usage["transcription"] == {"requestCount": 1, "totalTokens": 82, "totalCents": 0.0148}


async def test_usage_sums_the_transcriptions_apart_too(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    account_id = await account_id_of(db_connection, token)
    await db_connection.execute(
        insert(UsageRecord.__table__),
        [
            usage_row(account_id, datetime(2026, 9, 1, tzinfo=UTC), 2000, 0.2),
            usage_row(account_id, datetime(2026, 9, 2, tzinfo=UTC), 80, 0.01, kind="transcription"),
            usage_row(
                account_id,
                datetime(2026, 9, 3, tzinfo=UTC),
                40,
                0.02,
                "provider_error",
                kind="transcription",
            ),
        ],
    )

    usage = await read_usage(api, token)

    assert (usage["requestCount"], usage["totalTokens"], usage["totalCents"]) == (3, 2120, 0.23)
    assert usage["transcription"] == {"requestCount": 2, "totalTokens": 120, "totalCents": 0.03}


async def test_usage_sums_the_privacy_checks_apart_too(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    account_id = await account_id_of(db_connection, token)
    await db_connection.execute(
        insert(UsageRecord.__table__),
        [
            usage_row(account_id, datetime(2026, 9, 1, tzinfo=UTC), 2000, 0.2),
            usage_row(account_id, datetime(2026, 9, 1, tzinfo=UTC), 1300, 0.01, kind="privacy"),
            usage_row(
                account_id,
                datetime(2026, 9, 2, tzinfo=UTC),
                1200,
                0.02,
                "personal_data",
                kind="privacy",
            ),
            usage_row(account_id, datetime(2026, 9, 3, tzinfo=UTC), 80, 0.01, kind="transcription"),
        ],
    )

    usage = await read_usage(api, token)

    assert (usage["requestCount"], usage["totalTokens"], usage["totalCents"]) == (4, 4580, 0.24)
    assert usage["privacy"] == {"requestCount": 2, "totalTokens": 2500, "totalCents": 0.03}
    assert usage["transcription"] == {"requestCount": 1, "totalTokens": 80, "totalCents": 0.01}


async def test_record_that_cannot_be_written_does_not_fail_the_recognition(
    api: httpx.AsyncClient, db_connection: AsyncConnection, caplog: pytest.LogCaptureFixture
) -> None:
    token = await create_account(api)
    account_id = await account_id_of(db_connection, token)

    async def delete_the_account(request: httpx.Request) -> httpx.Response:
        # The record then violates its foreign key.
        await db_connection.execute(delete(Account).where(Account.id == account_id))
        return httpx.Response(200, json=completion(model_output(ITEM_OUTPUT)))

    with caplog.at_level(logging.INFO), respx.mock:
        privacy_check()
        respx.post(OPENROUTER_URL).mock(side_effect=delete_the_account)
        response = await post_photo(api, token)

    assert response.status_code == 200
    assert len(response.json()["items"]) == 1
    assert recognize_log_fields(caplog)["usage_record_error"] == "IntegrityError"
    assert str(account_id) not in caplog.text
    assert await usage_records(db_connection) == []
