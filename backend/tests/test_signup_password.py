"""`POST /api/accounts` on a server with a sign-up password: the requests it refuses, the one it
accepts, the bodies it rejects, and the password kept out of the logs."""

import logging
from collections.abc import Callable

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.auth.tokens import is_well_formed
from app.config import Settings
from app.models import Account
from tests.conftest import bearer
from tests.passkeys import FakeAuthenticator, creation_body, creation_options

pytestmark = pytest.mark.anyio

SIGNUP_PASSWORD = "test-signup-password"
MISSING_PASSWORD = "Send the sign-up password."
WRONG_PASSWORD = "The sign-up password is wrong."


@pytest.fixture
def app_settings(make_settings: Callable[..., Settings]) -> Settings:
    return make_settings(signup_password=SIGNUP_PASSWORD)


async def account_count(db_connection: AsyncConnection) -> int:
    return await db_connection.scalar(select(func.count()).select_from(Account)) or 0


async def post_raw(api: httpx.AsyncClient, body: bytes) -> httpx.Response:
    return await api.post(
        "/api/accounts", content=body, headers={"Content-Type": "application/json"}
    )


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (None, MISSING_PASSWORD),
        ({}, MISSING_PASSWORD),
        ({"signupPassword": None}, MISSING_PASSWORD),
        ({"signupPassword": ""}, WRONG_PASSWORD),
        ({"signupPassword": "another-signup-password"}, WRONG_PASSWORD),
        ({"signupPassword": SIGNUP_PASSWORD.upper()}, WRONG_PASSWORD),
        # The API compares the password as it comes. Only the frontend trims what the user enters.
        ({"signupPassword": f" {SIGNUP_PASSWORD}"}, WRONG_PASSWORD),
        ({"signupPassword": SIGNUP_PASSWORD[:-1]}, WRONG_PASSWORD),
    ],
)
async def test_sign_up_without_the_password_is_refused(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    body: dict[str, object] | None,
    message: str,
) -> None:
    response = await api.post("/api/accounts", json=body)

    assert response.status_code == 403
    assert response.json() == {
        "error": {
            "code": "invalid_signup_password",
            "message": message,
            "details": None,
            "categories": None,
        },
        "usage": None,
    }
    assert await account_count(db_connection) == 0


async def test_the_sign_up_password_creates_an_account(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    response = await api.post("/api/accounts", json={"signupPassword": SIGNUP_PASSWORD})

    assert response.status_code == 201
    assert is_well_formed(response.json()["token"])
    assert await account_count(db_connection) == 1
    # The token works like any other.
    me = await api.get("/api/accounts/me", headers=bearer(response.json()["token"]))
    assert me.status_code == 200


@pytest.mark.parametrize(
    ("body", "field", "code"),
    [
        (b'{"signupPassword": "' + b"x" * 129 + b'"}', "body.signupPassword", "string_too_long"),
        (b'{"signupPassword": 12345678901234567}', "body.signupPassword", "string_type"),
        (b'{"password": "test-signup-password"}', "body.password", "extra_forbidden"),
        (b'["test-signup-password"]', "body", "model_attributes_type"),
        (b'{"signupPassword": "\\ud800"}', "body.signupPassword", "string_unicode"),
    ],
)
async def test_a_malformed_body_is_rejected_without_echoing_it(
    api: httpx.AsyncClient, db_connection: AsyncConnection, body: bytes, field: str, code: str
) -> None:
    response = await post_raw(api, body)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "invalid_request"
    assert [(detail["field"], detail["code"]) for detail in error["details"]] == [(field, code)]
    assert "xxxxxxxx" not in response.text
    assert SIGNUP_PASSWORD not in response.text
    assert await account_count(db_connection) == 0


async def test_the_password_stays_out_of_the_logs(
    api: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    wrong = "another-signup-password"
    with caplog.at_level(logging.DEBUG):
        refused = await api.post("/api/accounts", json={"signupPassword": wrong})
        created = await api.post("/api/accounts", json={"signupPassword": SIGNUP_PASSWORD})

    assert (refused.status_code, created.status_code) == (403, 201)
    # The refusal is in the request log, so the operator can see guesses.
    assert '"error_code": "invalid_signup_password"' in caplog.text
    assert SIGNUP_PASSWORD not in caplog.text
    assert wrong not in caplog.text


async def test_a_creation_with_a_passkey_needs_the_password_on_both_routes(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    for password, message in [(None, MISSING_PASSWORD), ("wrong", WRONG_PASSWORD)]:
        response = await creation_options(api, signup_password=password)
        assert response.status_code == 403
        assert response.json()["error"]["message"] == message
    options = await creation_options(api, signup_password=SIGNUP_PASSWORD)
    assert options.status_code == 200
    body = creation_body(FakeAuthenticator(), options.json())

    # The password is checked before the challenges are spent, so the same body goes on.
    response = await api.post("/api/accounts/with-passkey", json=body)
    assert response.status_code == 403
    assert response.json()["error"]["message"] == MISSING_PASSWORD
    assert await account_count(db_connection) == 0
    response = await api.post("/api/accounts/with-passkey", json=body | {"signupPassword": "wrong"})
    assert response.status_code == 403
    assert response.json()["error"]["message"] == WRONG_PASSWORD

    response = await api.post(
        "/api/accounts/with-passkey", json=body | {"signupPassword": SIGNUP_PASSWORD}
    )

    assert response.status_code == 201, response.text
    assert is_well_formed(response.json()["secret"])
    assert await account_count(db_connection) == 1
