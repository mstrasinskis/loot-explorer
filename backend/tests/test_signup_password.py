"""The rules of sign-up on `POST /api/accounts` (ADR-0033, ADR-0034): with a sign-up password,
every creation sends it, the first included; without one, the instance takes its first catalog
and no other. The bodies it rejects, and the passwords kept out of the logs."""

import logging
from collections.abc import Callable

import anyio
import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.auth.tokens import is_well_formed
from app.config import Settings
from app.models import Account
from tests.conftest import TEST_PASSWORD, TEST_SIGNUP_PASSWORD, bearer, new_name
from tests.helpers import signed_in_secret

pytestmark = pytest.mark.anyio

MISSING_PASSWORD = "Send the sign-up password."
WRONG_PASSWORD = "The sign-up password is wrong."
CLOSED = "This instance takes no new catalogs."


async def account_count(db_connection: AsyncConnection) -> int:
    return await db_connection.scalar(select(func.count()).select_from(Account)) or 0


def creation(**fields: object) -> dict[str, object]:
    return {"name": new_name(), "password": TEST_PASSWORD, **fields}


async def post_raw(api: httpx.AsyncClient, body: bytes) -> httpx.Response:
    return await api.post(
        "/api/accounts", content=body, headers={"Content-Type": "application/json"}
    )


def error(code: str, message: str) -> dict[str, object]:
    return {
        "error": {"code": code, "message": message, "details": None},
        "usage": None,
    }


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({}, MISSING_PASSWORD),
        ({"signupPassword": None}, MISSING_PASSWORD),
        ({"signupPassword": ""}, WRONG_PASSWORD),
        ({"signupPassword": "another-signup-password"}, WRONG_PASSWORD),
        ({"signupPassword": TEST_SIGNUP_PASSWORD.upper()}, WRONG_PASSWORD),
        # The API compares the password as it comes. Only the frontend trims what the user enters.
        ({"signupPassword": f" {TEST_SIGNUP_PASSWORD}"}, WRONG_PASSWORD),
        ({"signupPassword": TEST_SIGNUP_PASSWORD[:-1]}, WRONG_PASSWORD),
    ],
)
async def test_a_creation_without_the_sign_up_password_is_refused_the_first_too(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    fields: dict[str, object],
    message: str,
) -> None:
    response = await api.post("/api/accounts", json=creation(**fields))

    assert response.status_code == 403
    assert response.json() == error("invalid_signup_password", message)
    assert await account_count(db_connection) == 0


async def test_the_sign_up_password_creates_every_catalog(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    for _ in range(3):
        response = await api.post(
            "/api/accounts", json=creation(signupPassword=TEST_SIGNUP_PASSWORD)
        )

        assert response.status_code == 201
        assert is_well_formed(signed_in_secret(response))
        me = await api.get("/api/accounts/me", headers=bearer(signed_in_secret(response)))
        assert me.status_code == 200
    assert await account_count(db_connection) == 3


class TestWithoutASignUpPassword:
    @pytest.fixture
    def app_settings(self, make_settings: Callable[..., Settings]) -> Settings:
        return make_settings(signup_password=None)

    async def test_the_first_catalog_is_taken_and_no_other(
        self, api: httpx.AsyncClient, db_connection: AsyncConnection
    ) -> None:
        # A sign-up password that the instance does not have is ignored.
        first = await api.post("/api/accounts", json=creation(signupPassword="anything at all"))

        assert first.status_code == 201
        for fields in ({}, {"signupPassword": TEST_SIGNUP_PASSWORD}):
            response = await api.post("/api/accounts", json=creation(**fields))
            assert response.status_code == 403
            assert response.json() == error("signup_closed", CLOSED)
        assert await account_count(db_connection) == 1

    async def test_creations_sent_at_once_make_one_catalog(
        self, api: httpx.AsyncClient, db_connection: AsyncConnection
    ) -> None:
        statuses: list[int] = []

        async def create() -> None:
            statuses.append((await api.post("/api/accounts", json=creation())).status_code)

        async with anyio.create_task_group() as group:
            for _ in range(4):
                group.start_soon(create)

        assert sorted(statuses) == [201, 403, 403, 403]
        assert await account_count(db_connection) == 1

    async def test_the_catalogs_deletion_opens_sign_up_again(
        self, api: httpx.AsyncClient, db_connection: AsyncConnection
    ) -> None:
        secret = signed_in_secret(await api.post("/api/accounts", json=creation()))
        response = await api.request(
            "DELETE", "/api/accounts/me", json={"password": TEST_PASSWORD}, headers=bearer(secret)
        )
        assert response.status_code == 204

        assert (await api.post("/api/accounts", json=creation())).status_code == 201


@pytest.mark.parametrize(
    ("body", "field", "code"),
    [
        (
            b'{"name": "Ana Lee", "password": "correct horse battery", "signupPassword": "'
            + b"x" * 129
            + b'"}',
            "body.signupPassword",
            "string_too_long",
        ),
        (
            b'{"name": "Ana Lee", "password": "correct horse battery", '
            b'"signupPassword": 12345678901234567}',
            "body.signupPassword",
            "string_type",
        ),
        (
            b'{"name": "Ana Lee", "password": "correct horse battery", "token": "x"}',
            "body.token",
            "extra_forbidden",
        ),
        (b'{"password": "correct horse battery"}', "body.name", "missing"),
        (b'{"name": "Ana Lee"}', "body.password", "missing"),
        (b'["test-signup-password"]', "body", "model_attributes_type"),
        (
            b'{"name": "Ana Lee", "password": "correct horse battery", '
            b'"signupPassword": "\\ud800"}',
            "body.signupPassword",
            "string_unicode",
        ),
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
    assert TEST_PASSWORD not in response.text
    assert await account_count(db_connection) == 0


async def test_the_passwords_stay_out_of_the_logs(
    api: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    wrong = "another-signup-password"
    with caplog.at_level(logging.DEBUG):
        refused = await api.post("/api/accounts", json=creation(signupPassword=wrong))
        created = await api.post(
            "/api/accounts", json=creation(signupPassword=TEST_SIGNUP_PASSWORD)
        )

    assert (refused.status_code, created.status_code) == (403, 201)
    # The refusal is in the request log, so the operator can see guesses.
    assert '"error_code": "invalid_signup_password"' in caplog.text
    for secret in (TEST_SIGNUP_PASSWORD, wrong, TEST_PASSWORD):
        assert secret not in caplog.text
