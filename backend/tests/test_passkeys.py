"""Passkeys and the sign-in: adding a passkey, signing in with it, the sign-ins of the devices,
creating a catalog with a passkey, the backup token, the confirmation that a sign-in gives to
change the keys, and what each refuses (ADR-0030, ADR-0031)."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncConnection
from webauthn.helpers import bytes_to_base64url

from app.auth.sign_ins import SIGN_IN_DAYS
from app.auth.tokens import is_well_formed
from app.models import Account, Passkey, PasskeyChallenge, SignIn
from tests.conftest import bearer, create_account
from tests.items import ITEM, new_id, put_item
from tests.passkeys import (
    FakeAuthenticator,
    add_passkey,
    confirmation_by,
    create_with_passkey,
    creation_body,
    creation_options,
    sign_in_with,
)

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
    confirmation = await confirmation_by(api, secret, first_authenticator)
    removed = await api.request(
        "DELETE",
        f"/api/passkeys/{first.json()['id']}",
        json={"confirmation": confirmation},
        headers=bearer(secret),
    )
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

    # From a passkey's sign-in, as a person whose token leaked would, with a confirmation
    confirmation = await confirmation_by(api, secret, authenticator)
    replaced = await api.post(
        "/api/accounts/me/token", json={"confirmation": confirmation}, headers=bearer(secret)
    )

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


async def account_count(db_connection: AsyncConnection) -> int:
    return await db_connection.scalar(select(func.count()).select_from(Account)) or 0


async def test_a_catalog_created_with_a_passkey_has_no_token(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    before = now_ms()

    created, authenticator = await create_with_passkey(api, label="This device")

    assert created.status_code == 201, created.text
    body = created.json()
    assert set(body) == {"secret", "expiresAt", "createdAt"}
    assert is_well_formed(body["secret"])
    assert before <= body["createdAt"] <= now_ms()
    secret = body["secret"]
    # The account has no token, and the passkey's user handle is its ID.
    [account] = (await db_connection.execute(select(Account))).all()
    assert (account.token_hash, account.wrapped_key) == (None, None)
    assert authenticator.user_handle == account.id.bytes
    me = (await api.get("/api/accounts/me", headers=bearer(secret))).json()
    assert (me["signedInBy"], me["hasToken"], me["itemCount"]) == ("passkey", False, 0)
    # The sign-in opens the sealed catalog.
    assert (await put_item(api, secret, new_id(), ITEM)).status_code == 201
    assert await item_names(api, secret) == [ITEM["name"]]
    listed = (await api.get("/api/passkeys", headers=bearer(secret))).json()
    assert [entry["label"] for entry in listed["passkeys"]] == ["This device"]
    # The passkey signs in again, as on another device.
    signed_in = await sign_in_with(api, authenticator)
    assert signed_in.status_code == 201
    assert await item_names(api, signed_in.json()["secret"]) == [ITEM["name"]]
    # An account created with a token has one.
    me = (await api.get("/api/accounts/me", headers=bearer(await create_account(api)))).json()
    assert (me["signedInBy"], me["hasToken"]) == ("token", True)


async def test_a_creation_spends_only_its_own_challenges(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    invalid = "invalid_request"

    # A registration's challenges, of an existing account, create nothing.
    registration = (await api.post("/api/passkeys/options", headers=bearer(token))).json()
    response = await api.post(
        "/api/accounts/with-passkey", json=creation_body(FakeAuthenticator(), registration)
    )
    assert (response.status_code, response.json()["error"]["code"]) == (400, invalid)
    # A creation's challenges add no passkey to an existing account.
    creation = (await creation_options(api)).json()
    response = await api.post(
        "/api/passkeys", json=creation_body(FakeAuthenticator(), creation), headers=bearer(token)
    )
    assert (response.status_code, response.json()["error"]["code"]) == (400, invalid)
    assert (await api.get("/api/passkeys", headers=bearer(token))).json() == {"passkeys": []}
    # A user handle that is not the ID the options gave
    creation = (await creation_options(api)).json()
    forger = FakeAuthenticator()
    registration_response = forger.register(creation["creation"])
    forger.user_handle = uuid.uuid4().bytes
    body = {
        "label": "Phone",
        "registration": registration_response,
        "assertion": forger.assert_(creation["assertion"]),
        "prf": forger.prf(creation["prfSalt"]),
    }
    response = await api.post("/api/accounts/with-passkey", json=body)
    assert (response.status_code, response.json()["error"]["code"]) == (400, invalid)
    # An assertion of another passkey than the one created
    creation = (await creation_options(api)).json()
    made, other = FakeAuthenticator(), FakeAuthenticator()
    body = {
        "label": "Phone",
        "registration": made.register(creation["creation"]),
        "assertion": other.assert_(creation["assertion"]),
        "prf": made.prf(creation["prfSalt"]),
    }
    response = await api.post("/api/accounts/with-passkey", json=body)
    assert (response.status_code, response.json()["error"]["code"]) == (400, invalid)
    assert await account_count(db_connection) == 1

    # A creation that verifies, once: a replay spends nothing, and the same passkey opens no
    # second catalog.
    creation = (await creation_options(api)).json()
    authenticator = FakeAuthenticator()
    body = creation_body(authenticator, creation)
    assert (await api.post("/api/accounts/with-passkey", json=body)).status_code == 201
    response = await api.post("/api/accounts/with-passkey", json=body)
    assert (response.status_code, response.json()["error"]["code"]) == (400, invalid)
    response, _ = await create_with_passkey(api, authenticator)
    assert response.status_code == 400
    assert response.json()["error"]["message"] == "This passkey is already added."
    assert await account_count(db_connection) == 2


async def test_a_backup_token_opens_a_catalog_created_with_a_passkey(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    created, authenticator = await create_with_passkey(api)
    secret = created.json()["secret"]
    assert (await put_item(api, secret, new_id(), ITEM)).status_code == 201

    confirmation = await confirmation_by(api, secret, authenticator)
    made = await api.post(
        "/api/accounts/me/token", json={"confirmation": confirmation}, headers=bearer(secret)
    )

    assert made.status_code == 200, made.text
    assert set(made.json()) == {"token"}
    token = made.json()["token"]
    assert is_well_formed(token)
    assert await item_names(api, token) == [ITEM["name"]]
    for credential in (token, secret):
        me = (await api.get("/api/accounts/me", headers=bearer(credential))).json()
        assert me["hasToken"] is True
    [account] = (await db_connection.execute(select(Account))).all()
    assert account.token_hash is not None and account.wrapped_key is not None
    # The passkey still signs in, and a second token replaces the first.
    assert (await sign_in_with(api, authenticator)).status_code == 201
    replaced = await api.post("/api/accounts/me/token", headers=bearer(token))
    assert replaced.status_code == 200
    assert (await api.get("/api/accounts/me", headers=bearer(token))).status_code == 401
    assert await item_names(api, replaced.json()["token"]) == [ITEM["name"]]


async def test_the_token_is_removed_from_a_passkey_sign_in_alone(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    assert (await put_item(api, token, new_id(), ITEM)).status_code == 201
    added, authenticator = await add_passkey(api, token)
    assert added.status_code == 201
    secret = (await sign_in_with(api, authenticator)).json()["secret"]

    # The token cannot remove itself.
    response = await api.delete("/api/accounts/me/token", headers=bearer(token))
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"
    assert await item_names(api, token) == [ITEM["name"]]

    async def remove_token() -> httpx.Response:
        confirmation = await confirmation_by(api, secret, authenticator)
        return await api.request(
            "DELETE",
            "/api/accounts/me/token",
            json={"confirmation": confirmation},
            headers=bearer(secret),
        )

    response = await remove_token()

    assert response.status_code == 204
    assert (await api.get("/api/accounts/me", headers=bearer(token))).status_code == 401
    me = (await api.get("/api/accounts/me", headers=bearer(secret))).json()
    assert (me["signedInBy"], me["hasToken"]) == ("passkey", False)
    assert await item_names(api, secret) == [ITEM["name"]]
    assert (await sign_in_with(api, authenticator)).status_code == 201
    # Without a token, there is none to remove, and a new one can be made.
    response = await remove_token()
    assert response.status_code == 400
    confirmation = await confirmation_by(api, secret, authenticator)
    made = await api.post(
        "/api/accounts/me/token", json={"confirmation": confirmation}, headers=bearer(secret)
    )
    assert made.status_code == 200


async def test_the_token_stays_while_it_is_the_only_key(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    added, authenticator = await add_passkey(api, token)
    secret = (await sign_in_with(api, authenticator)).json()["secret"]
    # With a token, the last passkey can go, confirmed by itself, and the sign-in it opened stays.
    confirmation = await confirmation_by(api, secret, authenticator)
    gone = await api.request(
        "DELETE",
        f"/api/passkeys/{added.json()['id']}",
        json={"confirmation": confirmation},
        headers=bearer(secret),
    )
    assert gone.status_code == 204

    # Without a passkey, nothing confirms the token's removal, so the token stays. (The guard
    # of app/auth/accounts.py, under the account's row lock, stops a removal that a parallel
    # removal of the last passkey would otherwise let through.)
    response = await api.post("/api/passkeys/confirmations/options", headers=bearer(secret))
    assert (response.status_code, response.json()["error"]["code"]) == (400, "invalid_request")
    response = await api.delete("/api/accounts/me/token", headers=bearer(secret))
    assert (response.status_code, response.json()["error"]["code"]) == (
        403,
        "confirmation_required",
    )
    assert (await api.get("/api/accounts/me", headers=bearer(token))).json()["hasToken"] is True


async def test_the_last_passkey_of_a_catalog_without_a_token_stays(api: httpx.AsyncClient) -> None:
    created, first_authenticator = await create_with_passkey(api)
    secret = created.json()["secret"]
    [first] = (await api.get("/api/passkeys", headers=bearer(secret))).json()["passkeys"]

    async def remove(passkey_id: str, confirmed_by: FakeAuthenticator) -> int:
        confirmation = await confirmation_by(api, secret, confirmed_by)
        response = await api.request(
            "DELETE",
            f"/api/passkeys/{passkey_id}",
            json={"confirmation": confirmation},
            headers=bearer(secret),
        )
        return response.status_code

    assert await remove(first["id"], first_authenticator) == 400
    assert (await sign_in_with(api, first_authenticator)).status_code == 201
    # With a second passkey, the first can go, and the second is then the last.
    confirmation = await confirmation_by(api, secret, first_authenticator)
    second, second_authenticator = await add_passkey(
        api, secret, label="Phone", confirmation=confirmation
    )
    assert second.status_code == 201, second.text
    second_id = second.json()["id"]
    assert await remove(first["id"], first_authenticator) == 204
    assert await remove(second_id, second_authenticator) == 400
    # A passkey of no account still gets 404.
    assert await remove(str(uuid.uuid4()), second_authenticator) == 404
    # With a backup token, the last passkey can go.
    confirmation = await confirmation_by(api, secret, second_authenticator)
    made = await api.post(
        "/api/accounts/me/token", json={"confirmation": confirmation}, headers=bearer(secret)
    )
    assert made.status_code == 200
    assert await remove(second_id, second_authenticator) == 204
    assert (await api.get("/api/passkeys", headers=bearer(secret))).json() == {"passkeys": []}


def error_of(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


async def test_a_sign_in_changes_the_keys_only_with_a_confirmation(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    assert (await put_item(api, token, new_id(), ITEM)).status_code == 201
    added, authenticator = await add_passkey(api, token, label="Mac")
    assert added.status_code == 201
    secret = (await sign_in_with(api, authenticator)).json()["secret"]
    headers = bearer(secret)
    required = (403, "confirmation_required")

    # Without a confirmation, none of the five requests goes through, and nothing changes.
    assert error_of(await api.post("/api/accounts/me/token", headers=headers)) == required
    assert error_of(await api.delete("/api/accounts/me/token", headers=headers)) == required
    assert error_of(await api.delete("/api/accounts/me", headers=headers)) == required
    passkey_url = f"/api/passkeys/{added.json()['id']}"
    assert error_of(await api.delete(passkey_url, headers=headers)) == required
    assert error_of((await add_passkey(api, secret, label="Phone"))[0]) == required
    me = (await api.get("/api/accounts/me", headers=bearer(token))).json()
    assert (me["hasToken"], me["itemCount"]) == (True, 1)
    listed = (await api.get("/api/passkeys", headers=headers)).json()
    assert [entry["label"] for entry in listed["passkeys"]] == ["Mac"]

    # With one by a passkey of the catalog, each goes through.
    async def confirmed() -> dict[str, Any]:
        return {"confirmation": await confirmation_by(api, secret, authenticator)}

    phone, _ = await add_passkey(
        api, secret, label="Phone", confirmation=(await confirmed())["confirmation"]
    )
    assert phone.status_code == 201, phone.text
    made = await api.post("/api/accounts/me/token", json=await confirmed(), headers=headers)
    assert made.status_code == 200, made.text
    new_token = made.json()["token"]
    assert (await api.get("/api/accounts/me", headers=bearer(token))).status_code == 401
    gone = await api.request(
        "DELETE", f"/api/passkeys/{phone.json()['id']}", json=await confirmed(), headers=headers
    )
    assert gone.status_code == 204, gone.text
    removed = await api.request(
        "DELETE", "/api/accounts/me/token", json=await confirmed(), headers=headers
    )
    assert removed.status_code == 204, removed.text
    assert (await api.get("/api/accounts/me", headers=bearer(new_token))).status_code == 401
    # The token itself needs none.
    made = await api.post("/api/accounts/me/token", json=await confirmed(), headers=headers)
    token = made.json()["token"]
    replaced = await api.post("/api/accounts/me/token", headers=bearer(token))
    assert replaced.status_code == 200
    token = replaced.json()["token"]
    assert await item_names(api, token) == [ITEM["name"]]
    deleted = await api.request(
        "DELETE", "/api/accounts/me", json=await confirmed(), headers=headers
    )
    assert deleted.status_code == 204, deleted.text
    assert (await api.get("/api/accounts/me", headers=headers)).status_code == 401
    assert (await api.get("/api/accounts/me", headers=bearer(token))).status_code == 401


async def test_a_confirmation_is_one_assertion_of_a_passkey_of_the_catalog(
    api: httpx.AsyncClient,
) -> None:
    token, other_token = await create_account(api), await create_account(api)
    added, authenticator = await add_passkey(api, token)
    _, other_authenticator = await add_passkey(api, other_token)
    secret = (await sign_in_with(api, authenticator)).json()["secret"]
    headers = bearer(secret)
    invalid = (400, "invalid_request")

    async def confirm_with(confirmation: dict[str, Any]) -> tuple[int, str | None]:
        """Make a token with the confirmation, and keep the token it makes."""
        nonlocal token
        response = await api.post(
            "/api/accounts/me/token", json={"confirmation": confirmation}, headers=headers
        )
        if response.status_code != 200:
            return error_of(response)
        token = response.json()["token"]
        return 200, None

    async def options() -> dict[str, Any]:
        response = await api.post("/api/passkeys/confirmations/options", headers=headers)
        assert response.status_code == 200, response.text
        return response.json()["request"]

    # A confirmation is spent by its request, whatever the request then does.
    confirmation = await confirmation_by(api, secret, authenticator)
    assert await confirm_with(confirmation) == (200, None)
    assert await confirm_with(confirmation) == invalid
    # Another ceremony's challenge is no confirmation: a sign-in's, a registration's.
    sign_in = (await api.post("/api/sign-ins/options")).json()
    assert await confirm_with(authenticator.assert_(sign_in["request"])) == invalid
    registration = (await api.post("/api/passkeys/options", headers=headers)).json()
    assert await confirm_with(authenticator.assert_(registration["assertion"])) == invalid
    # Another account's passkey confirms nothing, over this account's options or its own.
    assert await confirm_with(other_authenticator.assert_(await options())) == invalid
    other = await api.post("/api/passkeys/confirmations/options", headers=bearer(other_token))
    assert await confirm_with(other_authenticator.assert_(other.json()["request"])) == invalid
    # A signature of another key spends the challenge too.
    request = await options()
    forger = FakeAuthenticator()
    forger.credential_id = authenticator.credential_id
    assert await confirm_with(forger.assert_(request)) == invalid
    assert await confirm_with(authenticator.assert_(request)) == invalid
    # Nor is a body that is not WebAuthn's JSON one.
    assert await confirm_with({"id": "x"}) == invalid
    # A passkey removed since confirms nothing more, and the token needs no confirmation.
    request = await options()
    gone = await api.delete(f"/api/passkeys/{added.json()['id']}", headers=bearer(token))
    assert gone.status_code == 204
    assert await confirm_with(authenticator.assert_(request)) == invalid
    response = await api.post("/api/passkeys/confirmations/options", headers=headers)
    assert error_of(response) == invalid
    assert (await api.post("/api/accounts/me/token", headers=bearer(token))).status_code == 200


async def test_the_sign_in_routes_need_the_client_header(api: httpx.AsyncClient) -> None:
    request = api.build_request("POST", "/api/sign-ins/options")
    del request.headers["X-Requested-With"]

    response = await api.send(request)

    assert response.status_code == 403
