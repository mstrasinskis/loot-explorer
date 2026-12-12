"""The rules of sign-up on `POST /api/accounts/options` and `POST /api/accounts` (ADR-0033,
ADR-0043): with a sign-up password, every creation sends it, the first included, to the options
alone; without one, the instance takes its first catalog and no other. The creation checks the
rules again. The bodies the options reject, and the passwords kept out of the logs."""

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
from evals.authenticator import FakeAuthenticator
from tests.conftest import TEST_SIGNUP_PASSWORD, bearer, create_account, new_name
from tests.helpers import signed_in_secret
from tests.passkeys import confirmed

pytestmark = pytest.mark.anyio

MISSING_PASSWORD = "Send the sign-up password."
WRONG_PASSWORD = "The sign-up password is wrong."
CLOSED = "This instance takes no new catalogs."


async def account_count(db_connection: AsyncConnection) -> int:
    return await db_connection.scalar(select(func.count()).select_from(Account)) or 0


async def options(api: httpx.AsyncClient, **fields: object) -> httpx.Response:
    """The creation's options for a new name, with the fields given."""
    return await api.post("/api/accounts/options", json={"name": new_name(), **fields})


async def create(
    api: httpx.AsyncClient, asked: httpx.Response, authenticator: FakeAuthenticator | None = None
) -> httpx.Response:
    """The creation with the passkey that the options of `asked` make."""
    assert asked.status_code == 200, asked.text
    registration = (authenticator or FakeAuthenticator()).register(asked.json()["creation"])
    return await api.post("/api/accounts", json={"label": "Mac", "registration": registration})


async def post_raw(api: httpx.AsyncClient, body: bytes) -> httpx.Response:
    return await api.post(
        "/api/accounts/options", content=body, headers={"Content-Type": "application/json"}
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
    response = await options(api, **fields)

    assert response.status_code == 403
    assert response.json() == error("invalid_signup_password", message)
    assert await account_count(db_connection) == 0


async def test_the_sign_up_password_creates_every_catalog(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    for _ in range(3):
        secret = await create_account(api)

        assert is_well_formed(secret)
        me = await api.get("/api/accounts/me", headers=bearer(secret))
        assert me.status_code == 200
    assert await account_count(db_connection) == 3


async def test_a_creation_whose_options_took_no_sign_up_password_is_refused(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    app_settings: Settings,
) -> None:
    """The options of an instance without a sign-up password, which gets one before the
    creation, as a restart would give it."""
    app_settings.signup_password = None
    asked = await options(api)
    app_settings.signup_password = make_settings().signup_password

    response = await create(api, asked)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "invalid_signup_password"
    assert await account_count(db_connection) == 0


class TestWithoutASignUpPassword:
    @pytest.fixture
    def app_settings(self, make_settings: Callable[..., Settings]) -> Settings:
        return make_settings(signup_password=None)

    async def test_the_first_catalog_is_taken_and_no_other(
        self, api: httpx.AsyncClient, db_connection: AsyncConnection
    ) -> None:
        # A sign-up password that the instance does not have is ignored.
        first = await create(api, await options(api, signupPassword="anything at all"))

        assert first.status_code == 201
        for fields in ({}, {"signupPassword": TEST_SIGNUP_PASSWORD}):
            response = await options(api, **fields)
            assert response.status_code == 403
            assert response.json() == error("signup_closed", CLOSED)
        assert await account_count(db_connection) == 1

    async def test_creations_sent_at_once_make_one_catalog(
        self, api: httpx.AsyncClient, db_connection: AsyncConnection
    ) -> None:
        """Each creation's options found no catalog, so the creation's own check decides."""
        asked = [await options(api) for _ in range(4)]
        statuses: list[int] = []

        async def create_one(response: httpx.Response) -> None:
            statuses.append((await create(api, response)).status_code)

        async with anyio.create_task_group() as group:
            for response in asked:
                group.start_soon(create_one, response)

        assert sorted(statuses) == [201, 403, 403, 403]
        assert await account_count(db_connection) == 1

    async def test_the_catalogs_deletion_opens_sign_up_again(
        self, api: httpx.AsyncClient, db_connection: AsyncConnection
    ) -> None:
        passkey = FakeAuthenticator()
        secret = signed_in_secret(await create(api, await options(api), passkey))
        response = await api.request(
            "DELETE",
            "/api/accounts/me",
            json=await confirmed(api, secret, passkey),
            headers=bearer(secret),
        )
        assert response.status_code == 204

        assert (await create(api, await options(api))).status_code == 201


@pytest.mark.parametrize(
    ("body", "field", "code"),
    [
        (
            b'{"name": "Ana Lee", "signupPassword": "' + b"x" * 129 + b'"}',
            "body.signupPassword",
            "string_too_long",
        ),
        (
            b'{"name": "Ana Lee", "signupPassword": 12345678901234567}',
            "body.signupPassword",
            "string_type",
        ),
        (b'{"name": "Ana Lee", "password": "correct horse"}', "body.password", "extra_forbidden"),
        (b'{"signupPassword": "test-signup-password"}', "body.name", "missing"),
        (b'["test-signup-password"]', "body", "model_attributes_type"),
        (
            b'{"name": "Ana Lee", "signupPassword": "\\ud800"}',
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
    assert "correct horse" not in response.text
    assert await account_count(db_connection) == 0


async def test_the_sign_up_passwords_stay_out_of_the_logs(
    api: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    wrong = "another-signup-password"
    with caplog.at_level(logging.DEBUG):
        refused = await options(api, signupPassword=wrong)
        created = await create(api, await options(api, signupPassword=TEST_SIGNUP_PASSWORD))

    assert (refused.status_code, created.status_code) == (403, 201)
    # The refusal is in the request log, so the operator can see guesses.
    assert '"error_code": "invalid_signup_password"' in caplog.text
    for secret in (TEST_SIGNUP_PASSWORD, wrong):
        assert secret not in caplog.text
