"""The reset of a forgotten password, which a passkey of the account confirms (ADR-0042):
`POST /api/password-resets/options` and `POST /api/password-resets`."""

import uuid

import httpx
import pytest

from app.auth.passwords import WRONG_GUESSES
from tests.conftest import TEST_PASSWORD, bearer, create_account, new_name
from tests.helpers import signed_in_secret
from tests.passkeys import FakeAuthenticator, add_passkey, reset_with, sign_in_with

pytestmark = pytest.mark.anyio

NEW_PASSWORD = "a new phrase of a few words"


async def sign_in(api: httpx.AsyncClient, name: str, password: str) -> httpx.Response:
    return await api.post("/api/sign-ins/password", json={"name": name, "password": password})


async def is_signed_in(api: httpx.AsyncClient, secret: str) -> bool:
    response = await api.get("/api/accounts/me", headers=bearer(secret))
    assert response.status_code in (200, 401), response.text
    return response.status_code == 200


async def account_with_passkey(api: httpx.AsyncClient) -> tuple[str, str, FakeAuthenticator]:
    """A new account with a passkey: its name, the creation's sign-in and the passkey."""
    name = new_name()
    created = await create_account(api, name)
    added, authenticator = await add_passkey(api, created)
    assert added.status_code == 201, added.text
    return name, created, authenticator


async def test_a_passkey_sets_a_new_password_and_ends_every_sign_in(
    api: httpx.AsyncClient,
) -> None:
    name, created, authenticator = await account_with_passkey(api)
    elsewhere = signed_in_secret(await sign_in(api, name, TEST_PASSWORD))

    reset = await reset_with(api, authenticator, NEW_PASSWORD)

    assert reset.status_code == 201, reset.text
    # This device signs in, with the secret in the cookie alone, as a sign-in's.
    assert set(reset.json()) == {"expiresAt"}
    here = signed_in_secret(reset)
    me = await api.get("/api/accounts/me", headers=bearer(here))
    assert me.json()["signedInBy"] == "passkey"
    # Every other sign-in ends.
    assert not await is_signed_in(api, created)
    assert not await is_signed_in(api, elsewhere)
    # The new password signs in, the old one no longer.
    assert (await sign_in(api, name, TEST_PASSWORD)).status_code == 401
    assert (await sign_in(api, name, NEW_PASSWORD)).status_code == 201
    # The passkey stays, used.
    listed = (await api.get("/api/passkeys", headers=bearer(here))).json()["passkeys"]
    assert len(listed) == 1
    assert listed[0]["lastUsedAt"] is not None
    assert (await sign_in_with(api, authenticator)).status_code == 201


async def test_a_reset_lets_a_waiting_name_take_passwords_again(api: httpx.AsyncClient) -> None:
    name, _, authenticator = await account_with_passkey(api)
    for _ in range(WRONG_GUESSES):
        assert (await sign_in(api, name, "not the password")).status_code == 401
    assert (await sign_in(api, name, TEST_PASSWORD)).status_code == 429

    assert (await reset_with(api, authenticator, NEW_PASSWORD)).status_code == 201

    assert (await sign_in(api, name, NEW_PASSWORD)).status_code == 201


async def test_only_a_known_passkey_that_verifies_the_person_resets(
    api: httpx.AsyncClient,
) -> None:
    name, created, authenticator = await account_with_passkey(api)
    stranger = FakeAuthenticator()
    stranger.user_handle = uuid.uuid4().bytes
    # A forged assertion: the passkey's ID with another key's signature
    impostor = FakeAuthenticator()
    impostor.credential_id = authenticator.credential_id
    impostor.user_handle = authenticator.user_handle

    for refused in (stranger, impostor):
        response = await reset_with(api, refused, NEW_PASSWORD)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "unauthorized"
    authenticator.user_verified = False
    assert (await reset_with(api, authenticator, NEW_PASSWORD)).status_code == 401

    # Nothing changed.
    assert await is_signed_in(api, created)
    assert (await sign_in(api, name, TEST_PASSWORD)).status_code == 201


async def test_a_reset_and_a_sign_in_spend_only_their_own_challenges(
    api: httpx.AsyncClient,
) -> None:
    _, _, authenticator = await account_with_passkey(api)
    sign_in_options = (await api.post("/api/sign-ins/options")).json()["request"]
    reset_options = (await api.post("/api/password-resets/options")).json()["request"]

    as_reset = await api.post(
        "/api/password-resets",
        json={"assertion": authenticator.assert_(sign_in_options), "newPassword": NEW_PASSWORD},
    )
    as_sign_in = await api.post(
        "/api/sign-ins", json={"assertion": authenticator.assert_(reset_options)}
    )

    for response in (as_reset, as_sign_in):
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "invalid_request"


async def test_a_reset_spends_its_challenge_once(api: httpx.AsyncClient) -> None:
    _, _, authenticator = await account_with_passkey(api)
    options = (await api.post("/api/password-resets/options")).json()["request"]
    body = {"assertion": authenticator.assert_(options), "newPassword": NEW_PASSWORD}

    assert (await api.post("/api/password-resets", json=body)).status_code == 201
    replayed = await api.post("/api/password-resets", json=body)

    assert replayed.status_code == 400
    assert replayed.json()["error"]["code"] == "invalid_request"


async def test_a_new_password_out_of_bounds_spends_no_challenge(api: httpx.AsyncClient) -> None:
    name, _, authenticator = await account_with_passkey(api)
    options = (await api.post("/api/password-resets/options")).json()["request"]
    assertion = authenticator.assert_(options)

    short = await api.post(
        "/api/password-resets", json={"assertion": assertion, "newPassword": "too short"}
    )

    assert short.status_code == 400
    assert short.json()["error"]["details"][0]["field"] == "body.newPassword"
    assert (await sign_in(api, name, TEST_PASSWORD)).status_code == 201
    retried = await api.post(
        "/api/password-resets", json={"assertion": assertion, "newPassword": NEW_PASSWORD}
    )
    assert retried.status_code == 201


async def test_the_reset_routes_need_the_client_header(api: httpx.AsyncClient) -> None:
    for path in ("/api/password-resets/options", "/api/password-resets"):
        request = api.build_request("POST", path, json={})
        del request.headers["X-Requested-With"]

        assert (await api.send(request)).status_code == 403
