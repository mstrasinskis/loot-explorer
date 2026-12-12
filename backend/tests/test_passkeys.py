"""Passkeys, an account's only key (ADR-0043): the creation's first passkey, signing in with
one, the confirmation of what outlives a sign-in, adding a passkey in Settings, the sign-ins of
the devices, removing a passkey but the last, the backup flag, and what each refuses."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection
from webauthn.helpers import base64url_to_bytes

from app.auth.sign_ins import SIGN_IN_DAYS
from app.auth.tokens import is_well_formed
from app.config import Settings
from app.models import Passkey, PasskeyChallenge, SignIn
from tests.conftest import bearer, create_account, new_name
from tests.helpers import sign_in_cookie, signed_in_secret
from tests.items import ITEM, new_id, put_item
from tests.passkeys import FakeAuthenticator, add_passkey, confirmation, confirmed, sign_in_with

pytestmark = pytest.mark.anyio

UNAUTHORIZED = "unauthorized"


def now_ms() -> int:
    return int(datetime.now(UTC).timestamp() * 1000)


async def delete_passkey(
    api: httpx.AsyncClient, secret: str, passkey_id: str, confirm_with: FakeAuthenticator | None
) -> httpx.Response:
    """Remove a passkey as Settings does, confirmed by the passkey `confirm_with`, or by none for
    None."""
    body = await confirmed(api, secret, confirm_with)
    return await api.request(
        "DELETE", f"/api/passkeys/{passkey_id}", json=body, headers=bearer(secret)
    )


async def listed(api: httpx.AsyncClient, secret: str) -> list[dict[str, Any]]:
    response = await api.get("/api/passkeys", headers=bearer(secret))
    assert response.status_code == 200, response.text
    return response.json()["passkeys"]


async def add_passkey_with(
    api: httpx.AsyncClient, secret: str, assertion: dict[str, object]
) -> httpx.Response:
    """Add a new passkey to the account of `secret`, with `assertion` as its confirmation."""
    options = await api.post("/api/passkeys/options", headers=bearer(secret))
    registration = FakeAuthenticator().register(options.json()["creation"])
    body = {"confirmation": assertion, "label": "Phone", "registration": registration}
    return await api.post("/api/passkeys", json=body, headers=bearer(secret))


async def item_names(api: httpx.AsyncClient, secret: str) -> list[str]:
    response = await api.get("/api/items", headers=bearer(secret))
    assert response.status_code == 200, response.text
    return [item["name"] for item in response.json()["items"]]


async def test_the_creations_passkey_signs_in_and_opens_the_catalog(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    before = now_ms()
    authenticator = FakeAuthenticator()
    created = await create_account(api, authenticator=authenticator)
    assert (await put_item(api, created, new_id(), ITEM)).status_code == 201

    [passkey] = await listed(api, created)

    assert set(passkey) == {"id", "label", "backedUp", "createdAt", "lastUsedAt"}
    assert (passkey["label"], passkey["backedUp"], passkey["lastUsedAt"]) == (
        "This Mac",
        True,
        None,
    )
    assert before <= passkey["createdAt"] <= now_ms()
    # The row holds the passkey's ID and public key.
    [row] = (await db_connection.execute(select(Passkey))).all()
    assert row.credential_id == authenticator.credential_id
    assert row.sign_count == 0

    signed_in = await sign_in_with(api, authenticator)

    assert signed_in.status_code == 201, signed_in.text
    body = signed_in.json()
    # The secret is in the cookie alone.
    assert set(body) == {"expiresAt"}
    secret = signed_in_secret(signed_in)
    assert is_well_formed(secret)
    expected_expiry = now_ms() + SIGN_IN_DAYS * 24 * 3600 * 1000
    assert abs(body["expiresAt"] - expected_expiry) < 60_000
    assert sign_in_cookie(signed_in)["max-age"] == str(SIGN_IN_DAYS * 24 * 3600)
    # The sign-in opens the catalog, as the creation's does.
    assert await item_names(api, secret) == [ITEM["name"]]
    [used] = await listed(api, secret)
    assert used["id"] == passkey["id"]
    assert used["lastUsedAt"] is not None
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


async def test_a_passkey_added_in_settings_signs_in(api: httpx.AsyncClient) -> None:
    passkey = FakeAuthenticator()
    created = await create_account(api, authenticator=passkey)

    added, authenticator = await add_passkey(api, created, passkey, label="Phone")

    assert added.status_code == 201, added.text
    assert set(added.json()) == {"id", "label", "backedUp", "createdAt", "lastUsedAt"}
    assert added.json()["label"] == "Phone"
    assert [entry["label"] for entry in await listed(api, created)] == ["This Mac", "Phone"]
    assert (await sign_in_with(api, authenticator)).status_code == 201


async def test_a_signature_of_another_key_or_without_user_verification_is_refused(
    api: httpx.AsyncClient,
) -> None:
    authenticator = FakeAuthenticator()
    await create_account(api, authenticator=authenticator)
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
    authenticator = FakeAuthenticator()
    await create_account(api, authenticator=authenticator)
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
    stranger = FakeAuthenticator()
    created = await create_account(api)
    stranger_secret = await create_account(api, authenticator=stranger)
    options = (await api.post("/api/passkeys/options", headers=bearer(created))).json()
    body = {
        **await confirmed(api, stranger_secret, stranger),
        "label": "Phone",
        "registration": FakeAuthenticator().register(options["creation"]),
    }

    response = await api.post("/api/passkeys", json=body, headers=bearer(stranger_secret))

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"
    assert [entry["label"] for entry in await listed(api, stranger_secret)] == ["This Mac"]


async def test_a_registration_refuses_what_does_not_verify(api: httpx.AsyncClient) -> None:
    passkey = FakeAuthenticator()
    created = await create_account(api, authenticator=passkey)

    # A creation from another origin
    evil = FakeAuthenticator(origin="https://evil.example")
    response, _ = await add_passkey(api, created, passkey, evil)
    assert response.status_code == 400
    # A creation without user verification
    unverified = FakeAuthenticator(user_verified=False)
    response, _ = await add_passkey(api, created, passkey, unverified)
    assert response.status_code == 400
    # A body that is not WebAuthn's JSON
    body = {**await confirmed(api, created, passkey), "label": "Phone", "registration": {}}
    response = await api.post("/api/passkeys", json=body, headers=bearer(created))
    assert response.status_code == 400
    assert [entry["label"] for entry in await listed(api, created)] == ["This Mac"]

    # The same passkey twice
    response, _ = await add_passkey(api, created, passkey, passkey)
    assert response.status_code == 400
    assert response.json()["error"]["message"] == "This passkey is already added."


async def test_the_label_is_required_and_bounded(api: httpx.AsyncClient) -> None:
    passkey = FakeAuthenticator()
    created = await create_account(api, authenticator=passkey)

    for label, code in [("", "blank_label"), ("   ", "blank_label"), ("x" * 41, "string_too_long")]:
        response, _ = await add_passkey(api, created, passkey, label=label)
        assert response.status_code == 400, label
        [problem] = response.json()["error"]["details"]
        assert (problem["field"], problem["code"]) == ("body.label", code)

    response, _ = await add_passkey(api, created, passkey, label="x" * 40)
    assert response.status_code == 201


async def test_the_passkeys_are_listed_oldest_first_and_removed(api: httpx.AsyncClient) -> None:
    first_authenticator, stranger = FakeAuthenticator(), FakeAuthenticator()
    created = await create_account(api, authenticator=first_authenticator)
    stranger_secret = await create_account(api, authenticator=stranger)
    second, second_authenticator = await add_passkey(api, created, first_authenticator)
    third, _ = await add_passkey(api, created, first_authenticator, label="Tablet")
    assert second.status_code == 201 and third.status_code == 201
    signed_in = await sign_in_with(api, first_authenticator)
    assert signed_in.status_code == 201
    secret = signed_in_secret(signed_in)
    [first] = [entry for entry in await listed(api, created) if entry["label"] == "This Mac"]

    labels = [entry["label"] for entry in await listed(api, created)]
    assert labels == ["This Mac", "This iPhone", "Tablet"]

    # Another account's passkey is not found, and neither is a removed one.
    other = await delete_passkey(api, stranger_secret, str(first["id"]), stranger)
    assert other.status_code == 404
    # The passkey that is removed may confirm its own removal.
    removed = await delete_passkey(api, secret, str(first["id"]), first_authenticator)
    assert removed.status_code == 204
    again = await delete_passkey(api, created, str(first["id"]), second_authenticator)
    assert again.status_code == 404
    labels = [entry["label"] for entry in await listed(api, created)]
    assert labels == ["This iPhone", "Tablet"]
    # The removed passkey signs in no more, while the sign-in it opened stays until it ends.
    assert (await sign_in_with(api, first_authenticator)).status_code == 401
    assert (await sign_in_with(api, second_authenticator)).status_code == 201
    assert (await api.get("/api/accounts/me", headers=bearer(secret))).status_code == 200


async def test_a_sign_in_ends_on_its_device_or_everywhere(api: httpx.AsyncClient) -> None:
    authenticator = FakeAuthenticator()
    created = await create_account(api, authenticator=authenticator)
    here = signed_in_secret(await sign_in_with(api, authenticator))
    there = signed_in_secret(await sign_in_with(api, authenticator))

    assert (await api.delete("/api/sign-ins/current", headers=bearer(here))).status_code == 204
    assert (await api.get("/api/accounts/me", headers=bearer(here))).status_code == 401
    assert (await api.get("/api/accounts/me", headers=bearer(there))).status_code == 200

    # Everywhere: the creation's sign-in too
    assert (await api.delete("/api/sign-ins", headers=bearer(there))).status_code == 204
    assert (await api.get("/api/accounts/me", headers=bearer(there))).status_code == 401
    assert (await api.get("/api/accounts/me", headers=bearer(created))).status_code == 401
    # The passkey stays.
    assert (await sign_in_with(api, authenticator)).status_code == 201


async def test_an_expired_sign_in_is_rejected_and_dropped_by_the_next_sign_in(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    authenticator = FakeAuthenticator()
    await create_account(api, authenticator=authenticator)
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
    authenticator = FakeAuthenticator()
    await create_account(api, authenticator=authenticator)
    authenticator.sign_count = 5
    assert (await sign_in_with(api, authenticator)).status_code == 201

    assert (await sign_in_with(api, authenticator)).status_code == 401

    authenticator.sign_count = 6
    assert (await sign_in_with(api, authenticator)).status_code == 201


async def test_adding_a_passkey_needs_the_confirmation_of_a_passkey_of_the_account(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    passkey, stranger = FakeAuthenticator(), FakeAuthenticator()
    secret = await create_account(api, authenticator=passkey)
    await create_account(api, authenticator=stranger)

    for confirming, message in [
        (None, "Confirm with a passkey of the account."),
        (stranger, "The passkey is not the account's, or did not verify."),
    ]:
        response, _ = await add_passkey(api, secret, confirming)
        assert response.status_code == 403, message
        assert response.json()["error"] == {
            "code": "unconfirmed",
            "message": message,
            "details": None,
        }
    # A signature that does not verify
    passkey.user_verified = False
    response, _ = await add_passkey(api, secret, passkey)
    assert response.status_code == 403
    passkey.user_verified = True

    assert len((await db_connection.scalars(select(Passkey.id))).all()) == 2
    response, _ = await add_passkey(api, secret, passkey)
    assert response.status_code == 201
    assert len((await db_connection.scalars(select(Passkey.id))).all()) == 3


async def test_a_confirmation_serves_once_its_own_account_and_its_own_ceremony(
    api: httpx.AsyncClient,
) -> None:
    passkey, stranger = FakeAuthenticator(), FakeAuthenticator()
    secret = await create_account(api, authenticator=passkey)
    stranger_secret = await create_account(api, authenticator=stranger)
    used = await confirmation(api, secret, passkey)
    assert (await add_passkey_with(api, secret, used)).status_code == 201
    others = await confirmation(api, stranger_secret, passkey)
    sign_in_options = (await api.post("/api/sign-ins/options")).json()
    a_sign_ins = passkey.assert_(sign_in_options["request"])

    for refused in (used, others, a_sign_ins):
        response = await add_passkey_with(api, secret, refused)
        assert response.status_code == 400, response.text
        assert response.json()["error"]["code"] == "invalid_request"
    # Nor does a confirmation open a sign-in.
    confirmations = await confirmation(api, secret, passkey)
    assert (await api.post("/api/sign-ins", json={"assertion": confirmations})).status_code == 400


async def test_the_confirmations_options_allow_the_accounts_passkeys_alone(
    api: httpx.AsyncClient,
) -> None:
    passkey = FakeAuthenticator()
    secret = await create_account(api, authenticator=passkey)
    await create_account(api)

    response = await api.post("/api/confirmations/options", headers=bearer(secret))

    assert response.status_code == 200, response.text
    request = response.json()["request"]
    allowed = [base64url_to_bytes(entry["id"]) for entry in request["allowCredentials"]]
    assert allowed == [passkey.credential_id]
    assert request["userVerification"] == "required"
    assert request["rpId"] == "localhost"


async def test_the_options_name_the_account_and_leave_its_passkeys_out(
    api: httpx.AsyncClient,
) -> None:
    name, authenticator = new_name(), FakeAuthenticator()
    secret = await create_account(api, name, authenticator)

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
    authenticator = FakeAuthenticator()
    await create_account(api, authenticator=authenticator)
    [account_id] = (await db_connection.scalars(select(Passkey.account_id))).all()

    assert authenticator.user_handle == account_id.bytes
    # An assertion that names another account is refused.
    authenticator.user_handle = uuid.uuid4().bytes
    assert (await sign_in_with(api, authenticator)).status_code == 401


async def test_removing_a_passkey_needs_the_confirmation_of_a_passkey_of_the_account(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    passkey, stranger = FakeAuthenticator(), FakeAuthenticator()
    secret = await create_account(api, authenticator=passkey)
    await create_account(api, authenticator=stranger)
    added, _ = await add_passkey(api, secret, passkey)

    for confirming in (None, stranger):
        response = await delete_passkey(api, secret, added.json()["id"], confirming)
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "unconfirmed"

    assert len((await db_connection.scalars(select(Passkey.id))).all()) == 3


async def test_the_last_passkey_stays(api: httpx.AsyncClient) -> None:
    passkey = FakeAuthenticator()
    secret = await create_account(api, authenticator=passkey)
    [only] = await listed(api, secret)

    response = await delete_passkey(api, secret, str(only["id"]), passkey)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "last_passkey"
    assert (await sign_in_with(api, passkey)).status_code == 201
    # With a second, the first goes, and then the second stays.
    added, phone = await add_passkey(api, secret, passkey)
    assert (await delete_passkey(api, secret, str(only["id"]), phone)).status_code == 204
    response = await delete_passkey(api, secret, added.json()["id"], phone)
    assert response.status_code == 409
    assert (await sign_in_with(api, phone)).status_code == 201


async def test_a_passkey_that_stays_on_its_device_is_listed_so_until_a_use_reports_otherwise(
    api: httpx.AsyncClient,
) -> None:
    """The backup flag of each use: a passkey that a password manager later syncs, or one that a
    person stopped syncing."""
    passkey = FakeAuthenticator(backed_up=False)
    secret = await create_account(api, authenticator=passkey)
    assert [entry["backedUp"] for entry in await listed(api, secret)] == [False]

    passkey.backed_up = True
    assert (await sign_in_with(api, passkey)).status_code == 201
    assert [entry["backedUp"] for entry in await listed(api, secret)] == [True]

    passkey.backed_up = False
    added, _ = await add_passkey(api, secret, passkey)
    assert added.json()["backedUp"] is True
    assert [entry["backedUp"] for entry in await listed(api, secret)] == [False, True]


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

    def passkey(self) -> FakeAuthenticator:
        return FakeAuthenticator(rp_id="loot.example.com", origin=self.ADDRESS)

    async def test_a_passkey_belongs_to_the_host_of_the_address(
        self, api: httpx.AsyncClient
    ) -> None:
        first = self.passkey()
        created = await create_account(api, authenticator=first)
        options = await api.post("/api/passkeys/options", headers=bearer(created))
        authenticator = self.passkey()

        response, _ = await add_passkey(api, created, first, authenticator)

        assert options.json()["creation"]["rp"]["id"] == "loot.example.com"
        assert response.status_code == 201
        signed_in = await sign_in_with(api, authenticator)
        assert signed_in.status_code == 201

    async def test_the_default_address_answers_no_ceremony_of_another(
        self, api: httpx.AsyncClient
    ) -> None:
        first = self.passkey()
        created = await create_account(api, authenticator=first)

        # The origin and the relying party of the default BASE_URL
        response, _ = await add_passkey(api, created, first, FakeAuthenticator())
        assert response.status_code == 400
        # The right relying party from another origin
        other = FakeAuthenticator(rp_id="loot.example.com", origin="https://evil.example.com")
        response, _ = await add_passkey(api, created, first, other)
        assert response.status_code == 400
        # Nor does the account's own passkey confirm anything from another origin.
        first.origin = "https://evil.example.com"
        response, _ = await add_passkey(api, created, first, self.passkey())
        assert response.status_code == 403
