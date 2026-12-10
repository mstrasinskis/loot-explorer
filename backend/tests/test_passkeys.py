"""Passkeys and the sign-in with one: adding a passkey with the password, signing in with it, the
sign-ins of the devices, removing a passkey, and what each refuses (ADR-0034)."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection
from webauthn.helpers import base64url_to_bytes

from app.auth.sign_ins import SIGN_IN_DAYS
from app.auth.tokens import is_well_formed
from app.config import Settings
from app.models import Passkey, PasskeyChallenge, SignIn
from tests.conftest import TEST_PASSWORD, bearer, create_account, new_name
from tests.helpers import sign_in_cookie, signed_in_secret
from tests.items import ITEM, new_id, put_item
from tests.passkeys import FakeAuthenticator, add_passkey, sign_in_with

pytestmark = pytest.mark.anyio

UNAUTHORIZED = "unauthorized"


def now_ms() -> int:
    return int(datetime.now(UTC).timestamp() * 1000)


async def delete_passkey(
    api: httpx.AsyncClient, secret: str, passkey_id: str, password: str | None = TEST_PASSWORD
) -> httpx.Response:
    """Remove a passkey as Settings does, with the account's password, or without one for None."""
    body = None if password is None else {"password": password}
    return await api.request(
        "DELETE", f"/api/passkeys/{passkey_id}", json=body, headers=bearer(secret)
    )


async def item_names(api: httpx.AsyncClient, secret: str) -> list[str]:
    response = await api.get("/api/items", headers=bearer(secret))
    assert response.status_code == 200, response.text
    return [item["name"] for item in response.json()["items"]]


async def test_a_passkey_added_to_the_account_signs_in_and_opens_the_catalog(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    created = await create_account(api)
    assert (await put_item(api, created, new_id(), ITEM)).status_code == 201
    before = now_ms()

    added, authenticator = await add_passkey(api, created, label="This Mac")

    assert added.status_code == 201, added.text
    passkey = added.json()
    assert set(passkey) == {"id", "label", "createdAt", "lastUsedAt"}
    assert passkey["label"] == "This Mac"
    assert passkey["lastUsedAt"] is None
    assert before <= passkey["createdAt"] <= now_ms()
    # The row holds the passkey's ID and public key.
    [row] = (await db_connection.execute(select(Passkey))).all()
    assert row.credential_id == authenticator.credential_id
    assert row.sign_count == 0

    signed_in = await sign_in_with(api, authenticator)

    assert signed_in.status_code == 201, signed_in.text
    body = signed_in.json()
    # The secret is in the cookie alone, as the password's sign-in sets it.
    assert set(body) == {"expiresAt"}
    secret = signed_in_secret(signed_in)
    assert is_well_formed(secret)
    expected_expiry = now_ms() + SIGN_IN_DAYS * 24 * 3600 * 1000
    assert abs(body["expiresAt"] - expected_expiry) < 60_000
    assert sign_in_cookie(signed_in)["max-age"] == str(SIGN_IN_DAYS * 24 * 3600)
    # The sign-in opens the catalog, as the password's does.
    assert await item_names(api, secret) == [ITEM["name"]]
    me = await api.get("/api/accounts/me", headers=bearer(secret))
    assert me.json()["signedInBy"] == "passkey"
    me = await api.get("/api/accounts/me", headers=bearer(created))
    assert me.json()["signedInBy"] == "password"
    listed = (await api.get("/api/passkeys", headers=bearer(secret))).json()
    assert [entry["id"] for entry in listed["passkeys"]] == [passkey["id"]]
    assert listed["passkeys"][0]["lastUsedAt"] is not None
    # The secret is stored as its digest alone.
    stored = (await db_connection.scalars(select(SignIn.secret_hash))).all()
    assert len(stored) == 2
    assert all(secret.encode() not in digest for digest in stored)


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
    created = await create_account(api)
    added, authenticator = await add_passkey(api, created)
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
    created = await create_account(api)
    added, authenticator = await add_passkey(api, created)
    assert added.status_code == 201
    options = (await api.post("/api/sign-ins/options")).json()
    body = {"assertion": authenticator.assert_(options["request"])}

    assert (await api.post("/api/sign-ins", json=body)).status_code == 201
    replayed = await api.post("/api/sign-ins", json=body)

    assert replayed.status_code == 400
    assert replayed.json()["error"]["code"] == "invalid_request"

    options = (await api.post("/api/sign-ins/options")).json()
    await db_connection.execute(
        update(PasskeyChallenge).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )
    body = {"assertion": authenticator.assert_(options["request"])}
    expired = await api.post("/api/sign-ins", json=body)
    assert expired.status_code == 400
    # The next ceremony drops the expired challenges.
    await api.post("/api/sign-ins/options")
    assert len((await db_connection.scalars(select(PasskeyChallenge.challenge))).all()) == 1


async def test_a_registration_challenge_is_the_accounts_own(api: httpx.AsyncClient) -> None:
    created, stranger_secret = await create_account(api), await create_account(api)
    options = (await api.post("/api/passkeys/options", headers=bearer(created))).json()
    authenticator = FakeAuthenticator()
    body = {
        "label": "Phone",
        "registration": authenticator.register(options["creation"]),
        "password": TEST_PASSWORD,
    }

    response = await api.post("/api/passkeys", json=body, headers=bearer(stranger_secret))

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"
    assert (await api.get("/api/passkeys", headers=bearer(stranger_secret))).json() == {
        "passkeys": []
    }


async def test_a_registration_refuses_what_does_not_verify(api: httpx.AsyncClient) -> None:
    created = await create_account(api)

    # A creation from another origin
    response, _ = await add_passkey(api, created, FakeAuthenticator(origin="https://evil.example"))
    assert response.status_code == 400
    # A creation without user verification
    response, _ = await add_passkey(api, created, FakeAuthenticator(user_verified=False))
    assert response.status_code == 400
    # A body that is not WebAuthn's JSON
    body = {"label": "Phone", "registration": {}, "password": TEST_PASSWORD}
    response = await api.post("/api/passkeys", json=body, headers=bearer(created))
    assert response.status_code == 400
    assert (await api.get("/api/passkeys", headers=bearer(created))).json() == {"passkeys": []}

    # The same passkey twice
    response, authenticator = await add_passkey(api, created)
    assert response.status_code == 201
    response, _ = await add_passkey(api, created, authenticator)
    assert response.status_code == 400
    assert response.json()["error"]["message"] == "This passkey is already added."


async def test_the_label_is_required_and_bounded(api: httpx.AsyncClient) -> None:
    created = await create_account(api)

    for label, code in [("", "blank_label"), ("   ", "blank_label"), ("x" * 41, "string_too_long")]:
        response, _ = await add_passkey(api, created, label=label)
        assert response.status_code == 400, label
        [problem] = response.json()["error"]["details"]
        assert (problem["field"], problem["code"]) == ("body.label", code)

    response, _ = await add_passkey(api, created, label="x" * 40)
    assert response.status_code == 201


async def test_the_passkeys_are_listed_oldest_first_and_removed(api: httpx.AsyncClient) -> None:
    created, stranger_secret = await create_account(api), await create_account(api)
    first, first_authenticator = await add_passkey(api, created, label="Mac")
    second, second_authenticator = await add_passkey(api, created, label="Phone")
    assert first.status_code == 201 and second.status_code == 201
    signed_in = await sign_in_with(api, first_authenticator)
    assert signed_in.status_code == 201
    secret = signed_in_secret(signed_in)

    listed = (await api.get("/api/passkeys", headers=bearer(created))).json()
    assert [entry["label"] for entry in listed["passkeys"]] == ["Mac", "Phone"]

    # Another account's passkey is not found, and neither is a removed one.
    other = await delete_passkey(api, stranger_secret, first.json()["id"])
    assert other.status_code == 404
    removed = await delete_passkey(api, secret, first.json()["id"])
    assert removed.status_code == 204
    again = await delete_passkey(api, created, first.json()["id"])
    assert again.status_code == 404
    listed = (await api.get("/api/passkeys", headers=bearer(created))).json()
    assert [entry["label"] for entry in listed["passkeys"]] == ["Phone"]
    # The removed passkey signs in no more, while the sign-in it opened stays until it ends.
    assert (await sign_in_with(api, first_authenticator)).status_code == 401
    assert (await sign_in_with(api, second_authenticator)).status_code == 201
    assert (await api.get("/api/accounts/me", headers=bearer(secret))).status_code == 200


async def test_a_sign_in_ends_on_its_device_or_everywhere(api: httpx.AsyncClient) -> None:
    created = await create_account(api)
    added, authenticator = await add_passkey(api, created)
    assert added.status_code == 201
    here = signed_in_secret(await sign_in_with(api, authenticator))
    there = signed_in_secret(await sign_in_with(api, authenticator))

    assert (await api.delete("/api/sign-ins/current", headers=bearer(here))).status_code == 204
    assert (await api.get("/api/accounts/me", headers=bearer(here))).status_code == 401
    assert (await api.get("/api/accounts/me", headers=bearer(there))).status_code == 200

    # Everywhere: the password's sign-in of the creation too
    assert (await api.delete("/api/sign-ins", headers=bearer(there))).status_code == 204
    assert (await api.get("/api/accounts/me", headers=bearer(there))).status_code == 401
    assert (await api.get("/api/accounts/me", headers=bearer(created))).status_code == 401
    # The passkey stays.
    assert (await sign_in_with(api, authenticator)).status_code == 201


async def test_an_expired_sign_in_is_rejected_and_dropped_by_the_next_sign_in(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    created = await create_account(api)
    added, authenticator = await add_passkey(api, created)
    assert added.status_code == 201
    secret = signed_in_secret(await sign_in_with(api, authenticator))
    # Both sign-ins expire: the creation's and the passkey's.
    await db_connection.execute(
        update(SignIn).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )

    response = await api.get("/api/accounts/me", headers=bearer(secret))

    assert response.status_code == 401
    assert response.json()["error"]["message"] == "The sign-in is not valid. Sign in again."
    assert (await sign_in_with(api, authenticator)).status_code == 201
    assert len((await db_connection.scalars(select(SignIn.id))).all()) == 1


async def test_a_sign_count_that_does_not_grow_is_refused(api: httpx.AsyncClient) -> None:
    # A passkey that counts, such as a security key's: a count that stands still means a clone.
    created = await create_account(api)
    added, authenticator = await add_passkey(api, created)
    assert added.status_code == 201
    authenticator.sign_count = 5
    assert (await sign_in_with(api, authenticator)).status_code == 201

    assert (await sign_in_with(api, authenticator)).status_code == 401

    authenticator.sign_count = 6
    assert (await sign_in_with(api, authenticator)).status_code == 201


async def test_adding_a_passkey_needs_the_password(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    secret = await create_account(api)

    for password, message in [
        (None, "Send the current password."),
        ("not the password", "The password is wrong."),
    ]:
        response, _ = await add_passkey(api, secret, password=password)
        assert response.status_code == 403, password
        assert response.json()["error"]["code"] == "invalid_password"
        assert response.json()["error"]["message"] == message

    assert (await db_connection.scalars(select(Passkey.id))).all() == []
    response, _ = await add_passkey(api, secret)
    assert response.status_code == 201


async def test_the_options_name_the_account_and_leave_its_passkeys_out(
    api: httpx.AsyncClient,
) -> None:
    name = new_name()
    secret = await create_account(api, name)
    added, authenticator = await add_passkey(api, secret)
    assert added.status_code == 201

    response = await api.post("/api/passkeys/options", headers=bearer(secret))

    assert response.status_code == 200
    assert set(response.json()) == {"creation"}
    creation = response.json()["creation"]
    assert creation["user"]["name"] == name
    assert creation["user"]["displayName"] == name
    assert base64url_to_bytes(creation["user"]["id"]) == authenticator.user_handle
    assert creation["authenticatorSelection"]["residentKey"] == "required"
    assert creation["authenticatorSelection"]["userVerification"] == "required"
    excluded = [base64url_to_bytes(entry["id"]) for entry in creation["excludeCredentials"]]
    assert excluded == [authenticator.credential_id]
    # No extension: a passkey is only a way in.
    assert "prf" not in creation.get("extensions", {})


async def test_the_user_handle_of_a_passkey_is_its_accounts_id(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    secret = await create_account(api)
    added, authenticator = await add_passkey(api, secret)
    assert added.status_code == 201
    [account_id] = (await db_connection.scalars(select(Passkey.account_id))).all()

    assert authenticator.user_handle == account_id.bytes
    # An assertion that names another account is refused.
    authenticator.user_handle = uuid.uuid4().bytes
    assert (await sign_in_with(api, authenticator)).status_code == 401


async def test_removing_a_passkey_needs_the_password_and_takes_the_last_one_too(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    secret = await create_account(api)
    added, authenticator = await add_passkey(api, secret)
    passkey_id = added.json()["id"]
    signed_in = signed_in_secret(await sign_in_with(api, authenticator))

    for password in (None, "not the password"):
        response = await delete_passkey(api, signed_in, passkey_id, password)
        assert response.status_code == 403, password
        assert response.json()["error"]["code"] == "invalid_password"
    assert len((await db_connection.scalars(select(Passkey.id))).all()) == 1

    # From the passkey's own sign-in, the account's only passkey
    response = await delete_passkey(api, signed_in, passkey_id)

    assert response.status_code == 204
    assert (await db_connection.scalars(select(Passkey.id))).all() == []
    assert (await sign_in_with(api, authenticator)).status_code == 401
    # The password still signs in.
    me = await api.get("/api/accounts/me", headers=bearer(secret))
    assert me.status_code == 200
    response = await api.post(
        "/api/sign-ins/password", json={"name": me.json()["name"], "password": TEST_PASSWORD}
    )
    assert response.status_code == 201


async def test_the_sign_in_routes_need_the_client_header(api: httpx.AsyncClient) -> None:
    request = api.build_request("POST", "/api/sign-ins/options")
    del request.headers["X-Requested-With"]

    response = await api.send(request)

    assert response.status_code == 403


class TestAnotherAddress:
    """BASE_URL decides the one origin that may answer a ceremony and the relying party of every
    passkey (ADR-0033)."""

    ADDRESS = "https://loot.example.com"

    @pytest.fixture
    def app_settings(self, make_settings: Callable[..., Settings]) -> Settings:
        return make_settings(base_url=self.ADDRESS)

    async def test_a_passkey_belongs_to_the_host_of_the_address(
        self, api: httpx.AsyncClient
    ) -> None:
        created = await create_account(api)
        options = await api.post("/api/passkeys/options", headers=bearer(created))
        authenticator = FakeAuthenticator(rp_id="loot.example.com", origin=self.ADDRESS)

        response, _ = await add_passkey(api, created, authenticator)

        assert options.json()["creation"]["rp"]["id"] == "loot.example.com"
        assert response.status_code == 201
        signed_in = await sign_in_with(api, authenticator)
        assert signed_in.status_code == 201

    async def test_the_default_address_answers_no_ceremony_of_another(
        self, api: httpx.AsyncClient
    ) -> None:
        created = await create_account(api)

        # The origin and the relying party of the default BASE_URL
        response, _ = await add_passkey(api, created, FakeAuthenticator())
        assert response.status_code == 400
        # The right relying party from another origin
        other = FakeAuthenticator(rp_id="loot.example.com", origin="http://loot.example.com")
        response, _ = await add_passkey(api, created, other)
        assert response.status_code == 400
