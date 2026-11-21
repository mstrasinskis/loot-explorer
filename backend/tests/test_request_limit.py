"""The limit of the requests that call a model: each account's sliding minute, the 429 with its
Retry-After, and the routes that share it."""

import uuid
from collections.abc import Callable

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.request_limit import RequestLimit
from tests.conftest import bearer, create_account, without_accounts
from tests.helpers import CLIENT_HEADERS, TRANSCRIPTIONS_URL, WEBM_BYTES, transcription

ACCOUNT = uuid.UUID(int=1)
OTHER_ACCOUNT = uuid.UUID(int=2)
SESSION_ID = uuid.UUID(int=3)

# Every route whose request calls a model, the import among them for its embeddings. The saves of
# the items and the needs of the trials, whose background tasks embed, stay outside.
LIMITED_ROUTES = {
    ("POST", "/api/catalog/import"),
    ("POST", "/api/recognize"),
    ("POST", "/api/photos/check"),
    ("POST", "/api/transcribe"),
    ("POST", "/api/items/duplicates"),
    ("POST", "/api/functions/refresh"),
    ("POST", "/api/assistant/messages"),
    ("POST", "/api/decluttering/sessions"),
    ("POST", "/api/decluttering/sessions/{session_id}/messages"),
    ("POST", "/api/before-you-buy/recognize"),
    ("POST", "/api/before-you-buy/sessions"),
    ("POST", "/api/before-you-buy/sessions/{session_id}/messages"),
}
# The routes that take a password, whose wrong guesses a name's own limit refuses with 429
# (tests/test_accounts.py)
PASSWORD_ROUTES = {
    ("POST", "/api/sign-ins/password"),
    ("PUT", "/api/accounts/me/password"),
    ("DELETE", "/api/accounts/me"),
    ("POST", "/api/passkeys"),
    ("DELETE", "/api/passkeys/{passkey_id}"),
}


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_an_account_sends_its_limit_then_waits_for_its_first_request_to_leave() -> None:
    clock = Clock()
    limit = RequestLimit(3, clock)
    for seconds in (0, 10, 20):
        clock.now = 1000 + seconds
        assert limit.wait_seconds(ACCOUNT) is None

    clock.now = 1030
    assert limit.wait_seconds(ACCOUNT) == 30
    clock.now = 1059.5
    assert limit.wait_seconds(ACCOUNT) == 1
    clock.now = 1060
    assert limit.wait_seconds(ACCOUNT) is None
    # The minute now holds the requests of 1010, 1020 and 1060.
    assert limit.wait_seconds(ACCOUNT) == 10


def test_a_refused_request_does_not_count() -> None:
    clock = Clock()
    limit = RequestLimit(1, clock)
    assert limit.wait_seconds(ACCOUNT) is None

    for seconds in range(1, 60):
        clock.now = 1000 + seconds
        assert limit.wait_seconds(ACCOUNT) == 60 - seconds
    clock.now = 1060
    assert limit.wait_seconds(ACCOUNT) is None


def test_each_account_has_a_minute_of_its_own() -> None:
    limit = RequestLimit(1, Clock())

    assert limit.wait_seconds(ACCOUNT) is None
    assert limit.wait_seconds(ACCOUNT) == 60
    assert limit.wait_seconds(OTHER_ACCOUNT) is None


def test_every_route_that_calls_a_model_shares_the_accounts_minute(
    make_settings: Callable[..., Settings],
) -> None:
    app = without_accounts(create_app(make_settings(model_requests_per_minute=1)))

    with TestClient(app) as client:
        # Counted, though its body is no recording
        assert client.post("/api/transcribe", headers=CLIENT_HEADERS).status_code == 400
        for method, path in sorted(LIMITED_ROUTES):
            url = path.format(session_id=SESSION_ID)
            response = client.request(method, url, headers=CLIENT_HEADERS, json={})

            assert response.status_code == 429, url
            assert response.json()["error"]["code"] == "rate_limited"
            assert 1 <= int(response.headers["Retry-After"]) <= 60


def test_the_contract_documents_429_on_the_limited_routes_and_the_password_routes_alone(
    make_settings: Callable[..., Settings],
) -> None:
    paths = create_app(make_settings()).openapi()["paths"]
    documented = {
        (method.upper(), path)
        for path, operations in paths.items()
        for method, operation in operations.items()
        if "429" in operation["responses"]
    }

    assert documented == LIMITED_ROUTES | PASSWORD_ROUTES


@pytest.fixture
def app_settings(make_settings: Callable[..., Settings]) -> Settings:
    return make_settings(model_requests_per_minute=2)


async def transcribe(api: httpx.AsyncClient, token: str) -> httpx.Response:
    return await api.post(
        "/api/transcribe",
        files={"audio": ("recording", WEBM_BYTES, "audio/webm")},
        headers=bearer(token),
    )


@pytest.mark.anyio
async def test_a_request_over_the_limit_gets_429_and_reaches_no_model(
    api: httpx.AsyncClient, outbound: respx.MockRouter
) -> None:
    route = outbound.post(TRANSCRIPTIONS_URL).mock(
        return_value=httpx.Response(200, json=transcription("Where is my umbrella?"))
    )
    token = await create_account(api)
    other_token = await create_account(api)

    for _ in range(2):
        assert (await transcribe(api, token)).status_code == 200
    refused = await transcribe(api, token)

    assert refused.status_code == 429
    assert refused.json() == {
        "error": {
            "code": "rate_limited",
            "message": "More than 2 requests that call a model in a minute. "
            f"Try again in {refused.headers['Retry-After']} seconds.",
            "details": None,
            "categories": None,
        },
        "usage": None,
    }
    assert route.call_count == 2
    # Another account's minute is its own, and a route that calls no model has no limit.
    assert (await transcribe(api, other_token)).status_code == 200
    assert (await api.get("/api/usage", headers=bearer(token))).status_code == 200
