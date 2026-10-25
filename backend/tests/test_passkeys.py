"""Passkeys and the sign-in: adding a passkey, signing in with it, the sign-ins of the devices,
replacing the token, and what each refuses (ADR-0030)."""

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection
from webauthn.helpers import bytes_to_base64url

from app.accounts.sign_ins import SIGN_IN_DAYS
from app.accounts.tokens import is_well_formed
from app.models import Passkey, PasskeyChallenge, SignIn
from tests.conftest import bearer, create_account
from tests.items import ITEM, new_id, put_item
from tests.passkeys import FakeAuthenticator, add_passkey, sign_in_with

pytestmark = pytest.mark.anyio

UNAUTHORIZED = "unauthorized"


def now_ms() -> int:
    return int(datetime.now(UTC).timestamp() * 1000)


async def item_names(api: httpx.AsyncClient, secret: str) -> list[str]:
    response = await api.get("/api/items", headers=bearer(secret))
    assert response.status_code == 200, response.text
    return [item["name"] for item in response.json()["items"]]


async def test_a_passkey_added_to_the_account_signs_in_and_opens_the_catalog(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    assert (await put_item(api, token, new_id(), ITEM)).status_code == 201
    before = now_ms()

    added, authenticator = await add_passkey(api, token, label="This Mac")

    assert added.status_code == 201, added.text
    passkey = added.json()
    assert set(passkey) == {"id", "label", "createdAt", "lastUsedAt"}
    assert passkey["label"] == "This Mac"
    assert passkey["lastUsedAt"] is None
    assert before <= passkey["createdAt"] <= now_ms()
    # The row holds the public key and the account key sealed for the PRF bytes, never the bytes.
    [row] = (await db_connection.execute(select(Passkey))).all()
    assert row.credential_id == authenticator.credential_id
    assert row.sign_count == 0

    signed_in = await sign_in_with(api, authenticator)

    assert signed_in.status_code == 201, signed_in.text
    body = signed_in.json()
    assert set(body) == {"secret", "expiresAt"}
    assert is_well_formed(body["secret"])
    expected_expiry = now_ms() + SIGN_IN_DAYS * 24 * 3600 * 1000
    assert abs(body["expiresAt"] - expected_expiry) < 60_000
    # The sign-in opens the sealed catalog, as the token does.
    assert await item_names(api, body["secret"]) == [ITEM["name"]]
    me = await api.get("/api/accounts/me", headers=bearer(body["secret"]))
    assert me.json()["signedInBy"] == "passkey"
    me = await api.get("/api/accounts/me", headers=bearer(token))
    assert me.json()["signedInBy"] == "token"
    listed = (await api.get("/api/passkeys", headers=bearer(body["secret"]))).json()
    assert [entry["id"] for entry in listed["passkeys"]] == [passkey["id"]]
    assert listed["passkeys"][0]["lastUsedAt"] is not None
    # The secret is stored as its digest alone.
    [stored] = (await db_connection.scalars(select(SignIn.secret_hash))).all()
    assert body["secret"].encode() not in stored


async def test_a_passkey_sign_in_needs_the_prf_bytes_that_sealed_the_account_key(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    added, authenticator = await add_passkey(api, token)
    assert added.status_code == 201

    other_bytes = bytes_to_base64url(bytes(32))
    response = await sign_in_with(api, authenticator, prf=other_bytes)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == UNAUTHORIZED
    assert (await db_connection.scalars(select(SignIn.id))).all() == []
    # The right bytes still sign in.
    assert (await sign_in_with(api, authenticator)).status_code == 201


async def test_a_passkey_the_server_does_not_know_cannot_sign_in(api: httpx.AsyncClient) -> None:
    await create_account(api)
    stranger = FakeAuthenticator()
    stranger.user_handle = uuid.uuid4().bytes

    response = await sign_in_with(api, stranger)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == UNAUTHORIZED


async def test_a_signature_of_another_key_or_without_user_verification_is_refused(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    added, authenticator = await add_passkey(api, token)
    assert added.status_code == 201
    # A forged assertion: the passkey's ID with another key's signature
    impostor = FakeAuthenticator()
    impostor.credential_id = authenticator.credential_id
    impostor.user_handle = authenticator.user_handle

    assert (await sign_in_with(api, impostor)).status_code == 401

    authenticator.user_verified = False
    response = await sign_in_with(api, authenticator)
    assert response.status_code == 401
    authenticator.user_verified = True
    assert (await sign_in_with(api, authenticator)).status_code == 201


async def test_a_challenge_is_spent_by_its_response_and_expires(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    added, authenticator = await add_passkey(api, token)
    assert added.status_code == 201
    options = (await api.post("/api/sign-ins/options")).json()
    body = {
        "assertion": authenticator.assert_(options["request"]),
        "prf": authenticator.prf(options["prfSalt"]),
    }

    assert (await api.post("/api/sign-ins", json=body)).status_code == 201
    replayed = await api.post("/api/sign-ins", json=body)

    assert replayed.status_code == 400
    assert replayed.json()["error"]["code"] == "invalid_request"

    options = (await api.post("/api/sign-ins/options")).json()
    await db_connection.execute(
        update(PasskeyChallenge).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )
    body = {
        "assertion": authenticator.assert_(options["request"]),
        "prf": authenticator.prf(options["prfSalt"]),
    }
    expired = await api.post("/api/sign-ins", json=body)
    assert expired.status_code == 400
    # The next ceremony drops the expired challenges.
    await api.post("/api/sign-ins/options")
    assert len((await db_connection.scalars(select(PasskeyChallenge.challenge))).all()) == 1


async def test_a_registration_challenge_is_the_accounts_own(api: httpx.AsyncClient) -> None:
    token, other_token = await create_account(api), await create_account(api)
    options = (await api.post("/api/passkeys/options", headers=bearer(token))).json()
    authenticator = FakeAuthenticator()
    body = {
        "label": "Phone",
        "registration": authenticator.register(options["creation"]),
        "assertion": authenticator.assert_(options["assertion"]),
        "prf": authenticator.prf(options["prfSalt"]),
    }

    response = await api.post("/api/passkeys", json=body, headers=bearer(other_token))

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"
    assert (await api.get("/api/passkeys", headers=bearer(other_token))).json() == {"passkeys": []}


async def test_a_registration_refuses_what_does_not_verify(api: httpx.AsyncClient) -> None:
    token = await create_account(api)

    # PRF bytes of the wrong length
    response, _ = await add_passkey(api, token, prf=bytes_to_base64url(bytes(16)))
    assert response.status_code == 400
    # A creation from another origin
    response, _ = await add_passkey(api, token, FakeAuthenticator(origin="https://evil.example"))
    assert response.status_code == 400
    # A creation without user verification
    response, _ = await add_passkey(api, token, FakeAuthenticator(user_verified=False))
    assert response.status_code == 400
    # An assertion of another passkey than the one created
    options = (await api.post("/api/passkeys/options", headers=bearer(token))).json()
    created, other = FakeAuthenticator(), FakeAuthenticator()
    other.user_handle = created.user_handle
    body = {
        "label": "Phone",
        "registration": created.register(options["creation"]),
        "assertion": other.assert_(options["assertion"]),
        "prf": created.prf(options["prfSalt"]),
    }
    response = await api.post("/api/passkeys", json=body, headers=bearer(token))
    assert response.status_code == 400
    # A body that is not WebAuthn's JSON
    body = {"label": "Phone", "registration": {}, "assertion": {}, "prf": "AA"}
    response = await api.post("/api/passkeys", json=body, headers=bearer(token))
    assert response.status_code == 400
    assert (await api.get("/api/passkeys", headers=bearer(token))).json() == {"passkeys": []}

    # The same passkey twice
    response, authenticator = await add_passkey(api, token)
    assert response.status_code == 201
    response, _ = await add_passkey(api, token, authenticator)
    assert response.status_code == 400
    assert response.json()["error"]["message"] == "This passkey is already added."


async def test_the_label_is_required_and_bounded(api: httpx.AsyncClient) -> None:
    token = await create_account(api)

    for label, code in [("", "blank_label"), ("   ", "blank_label"), ("x" * 41, "string_too_long")]:
        response, _ = await add_passkey(api, token, label=label)
        assert response.status_code == 400, label
        [problem] = response.json()["error"]["details"]
        assert (problem["field"], problem["code"]) == ("body.label", code)

    response, _ = await add_passkey(api, token, label="x" * 40)
    assert response.status_code == 201


async def test_the_passkeys_are_listed_oldest_first_and_removed(api: httpx.AsyncClient) -> None:
    token, other_token = await create_account(api), await create_account(api)
    first, first_authenticator = await add_passkey(api, token, label="Mac")
    second, second_authenticator = await add_passkey(api, token, label="Phone")
    assert first.status_code == 201 and second.status_code == 201
    signed_in = await sign_in_with(api, first_authenticator)
    assert signed_in.status_code == 201
    secret = signed_in.json()["secret"]

    listed = (await api.get("/api/passkeys", headers=bearer(token))).json()
    assert [entry["label"] for entry in listed["passkeys"]] == ["Mac", "Phone"]

    # Another account's passkey is not found, and neither is a removed one.
    other = await api.delete(f"/api/passkeys/{first.json()['id']}", headers=bearer(other_token))
    assert other.status_code == 404
    removed = await api.delete(f"/api/passkeys/{first.json()['id']}", headers=bearer(secret))
    assert removed.status_code == 204
    again = await api.delete(f"/api/passkeys/{first.json()['id']}", headers=bearer(token))
    assert again.status_code == 404
    listed = (await api.get("/api/passkeys", headers=bearer(token))).json()
    assert [entry["label"] for entry in listed["passkeys"]] == ["Phone"]
    # The removed passkey signs in no more, while the sign-in it opened stays until it ends.
    assert (await sign_in_with(api, first_authenticator)).status_code == 401
    assert (await sign_in_with(api, second_authenticator)).status_code == 201
    assert (await api.get("/api/accounts/me", headers=bearer(secret))).status_code == 200


async def test_a_sign_in_ends_on_its_device_or_everywhere(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    added, authenticator = await add_passkey(api, token)
    assert added.status_code == 201
    here = (await sign_in_with(api, authenticator)).json()["secret"]
    there = (await sign_in_with(api, authenticator)).json()["secret"]

    # The token ends no sign-in.
    assert (await api.delete("/api/sign-ins/current", headers=bearer(token))).status_code == 204
    assert (await api.get("/api/accounts/me", headers=bearer(here))).status_code == 200

    assert (await api.delete("/api/sign-ins/current", headers=bearer(here))).status_code == 204
    assert (await api.get("/api/accounts/me", headers=bearer(here))).status_code == 401
    assert (await api.get("/api/accounts/me", headers=bearer(there))).status_code == 200

    assert (await api.delete("/api/sign-ins", headers=bearer(there))).status_code == 204
    assert (await api.get("/api/accounts/me", headers=bearer(there))).status_code == 401
    # The token and the passkey stay.
    assert (await api.get("/api/accounts/me", headers=bearer(token))).status_code == 200
    assert (await sign_in_with(api, authenticator)).status_code == 201


async def test_an_expired_sign_in_is_rejected_and_dropped_by_the_next_sign_in(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    added, authenticator = await add_passkey(api, token)
    assert added.status_code == 201
    secret = (await sign_in_with(api, authenticator)).json()["secret"]
    await db_connection.execute(
        update(SignIn).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )

    response = await api.get("/api/accounts/me", headers=bearer(secret))

    assert response.status_code == 401
    assert response.json()["error"]["message"] == "The account token is not valid."
    assert (await sign_in_with(api, authenticator)).status_code == 201
    assert len((await db_connection.scalars(select(SignIn.id))).all()) == 1


async def test_a_sign_count_that_does_not_grow_is_refused(api: httpx.AsyncClient) -> None:
    # A passkey that counts, such as a security key's: a count that stands still means a clone.
    token = await create_account(api)
    added, authenticator = await add_passkey(api, token)
    assert added.status_code == 201
    authenticator.sign_count = 5
    assert (await sign_in_with(api, authenticator)).status_code == 201

    assert (await sign_in_with(api, authenticator)).status_code == 401

    authenticator.sign_count = 6
    assert (await sign_in_with(api, authenticator)).status_code == 201


async def test_replacing_the_token_keeps_the_data_and_the_passkeys(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    assert (await put_item(api, token, new_id(), ITEM)).status_code == 201
    added, authenticator = await add_passkey(api, token)
    assert added.status_code == 201
    secret = (await sign_in_with(api, authenticator)).json()["secret"]

    # From a passkey's sign-in, as a person whose token leaked would
    replaced = await api.post("/api/accounts/me/token", headers=bearer(secret))

    assert replaced.status_code == 200
    assert set(replaced.json()) == {"token"}
    new_token = replaced.json()["token"]
    assert is_well_formed(new_token) and new_token != token
    assert (await api.get("/api/accounts/me", headers=bearer(token))).status_code == 401
    assert await item_names(api, new_token) == [ITEM["name"]]
    assert await item_names(api, secret) == [ITEM["name"]]
    assert (await sign_in_with(api, authenticator)).status_code == 201

    # From the token itself too
    replaced = await api.post("/api/accounts/me/token", headers=bearer(new_token))
    assert replaced.status_code == 200
    assert await item_names(api, replaced.json()["token"]) == [ITEM["name"]]


async def test_the_sign_in_routes_need_the_client_header(api: httpx.AsyncClient) -> None:
    request = api.build_request("POST", "/api/sign-ins/options")
    del request.headers["X-Requested-With"]

    response = await api.send(request)

    assert response.status_code == 403
