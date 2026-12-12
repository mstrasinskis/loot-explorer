"""The one-time codes (ADR-0043): a recovery code, the code for a new device that Settings gives,
`POST /api/one-time-codes`, the sign-in with either, `POST /api/sign-ins/code/options` and
`POST /api/sign-ins/code`, and the codes of app/auth/one_time_codes.py."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from webauthn.helpers import bytes_to_base64url

from app.auth.accounts import find_account
from app.auth.one_time_codes import read_code, set_device_code, set_recovery_code, show_code
from tests.conftest import bearer, create_account, new_name
from tests.helpers import signed_in_secret
from tests.passkeys import FakeAuthenticator, confirmed, sign_in_with, sign_in_with_code

pytestmark = pytest.mark.anyio


async def give_code(engine: AsyncEngine, name: str, now: datetime | None = None) -> str:
    """A recovery code for the account of `name`, made as the command makes it, in four groups."""
    async with AsyncSession(engine, expire_on_commit=False) as session:
        account = await find_account(session, name)
        assert account is not None
        code = await set_recovery_code(session, account.id, now or datetime.now(UTC))
    return show_code(code)


async def options_for(api: httpx.AsyncClient, name: str, code: str) -> httpx.Response:
    return await api.post("/api/sign-ins/code/options", json={"name": name, "code": code})


async def code_from_settings(
    api: httpx.AsyncClient, secret: str, passkey: FakeAuthenticator | None
) -> httpx.Response:
    """*Add a device* in Settings: a code for a new device, confirmed by the passkey, or by none
    for None."""
    body = await confirmed(api, secret, passkey)
    return await api.post("/api/one-time-codes", json=body, headers=bearer(secret))


async def is_signed_in(api: httpx.AsyncClient, secret: str) -> bool:
    response = await api.get("/api/accounts/me", headers=bearer(secret))
    assert response.status_code in (200, 401), response.text
    return response.status_code == 200


async def passkey_labels(api: httpx.AsyncClient, secret: str) -> list[str]:
    response = await api.get("/api/passkeys", headers=bearer(secret))
    assert response.status_code == 200, response.text
    return [passkey["label"] for passkey in response.json()["passkeys"]]


@pytest.mark.parametrize(
    "typed",
    ["ABCD-EFGH-JKMN-PQRS", "abcd efgh jkmn pqrs", "abcdefghjkmnpqrs", " ABCD - EFGH-JKMN  PQRS "],
)
def test_a_code_is_read_in_either_case_with_or_without_its_separators(typed: str) -> None:
    assert read_code(typed) == "ABCDEFGHJKMNPQRS"


def test_i_and_l_are_read_as_one_and_o_as_zero() -> None:
    assert read_code("il0o-1111-2222-3333") == "1100111122223333"


@pytest.mark.parametrize(
    "typed", ["", "ABCD-EFGH-JKMN-PQR", "ABCD-EFGH-JKMN-PQRST", "ABCD-EFGH-JKMN-PQRU", "ABCD+EFGH"]
)
def test_what_cannot_be_a_code_is_none(typed: str) -> None:
    assert read_code(typed) is None


async def test_a_recovery_code_adds_a_passkey_ends_every_other_sign_in_and_signs_this_device_in(
    api: httpx.AsyncClient, db_engine: AsyncEngine
) -> None:
    name, passkey = new_name(), FakeAuthenticator()
    signed_in = [
        await create_account(api, name, passkey),
        signed_in_secret(await sign_in_with(api, passkey)),
    ]
    other = await create_account(api)
    code = await give_code(db_engine, name)

    # The name whatever its case, and the code as a person may type it
    response, authenticator = await sign_in_with_code(
        api, name.upper(), code.lower().replace("-", " "), label="Kitchen iPad"
    )

    assert response.status_code == 201, response.text
    assert set(response.json()) == {"expiresAt"}
    secret = signed_in_secret(response)
    assert await is_signed_in(api, secret)
    assert [await is_signed_in(api, earlier) for earlier in signed_in] == [False, False]
    assert await is_signed_in(api, other)
    assert await passkey_labels(api, secret) == ["This Mac", "Kitchen iPad"]
    assert (await sign_in_with(api, authenticator)).status_code == 201
    assert (await sign_in_with(api, passkey)).status_code == 201


async def test_settings_gives_a_code_for_a_new_device_which_ends_no_sign_in(
    api: httpx.AsyncClient,
) -> None:
    name, passkey = new_name(), FakeAuthenticator()
    signed_in = [
        await create_account(api, name, passkey),
        signed_in_secret(await sign_in_with(api, passkey)),
    ]
    before = datetime.now(UTC)

    given = await code_from_settings(api, signed_in[0], passkey)

    assert given.status_code == 201, given.text
    assert set(given.json()) == {"code", "name", "expiresAt"}
    assert given.json()["name"] == name
    expires_at = datetime.fromtimestamp(given.json()["expiresAt"] / 1000, UTC)
    assert timedelta(minutes=9) < expires_at - before <= timedelta(minutes=10, seconds=1)
    assert read_code(given.json()["code"]) is not None
    assert given.json()["code"] == show_code(read_code(given.json()["code"]) or "")
    response, phone = await sign_in_with_code(api, name, given.json()["code"], label="Phone")
    assert response.status_code == 201, response.text
    assert [await is_signed_in(api, each) for each in signed_in] == [True, True]
    assert await passkey_labels(api, signed_in[0]) == ["This Mac", "Phone"]
    assert (await sign_in_with(api, phone)).status_code == 201


async def test_a_code_from_settings_needs_the_confirmation_of_a_passkey_of_the_account(
    api: httpx.AsyncClient,
) -> None:
    name, passkey, strangers = new_name(), FakeAuthenticator(), FakeAuthenticator()
    secret = await create_account(api, name, passkey)
    await create_account(api, authenticator=strangers)

    for confirming in (None, strangers):
        refused = await code_from_settings(api, secret, confirming)
        assert refused.status_code == 403, refused.text
        assert refused.json()["error"]["code"] == "unconfirmed"
    assert (await code_from_settings(api, secret, passkey)).status_code == 201


async def test_a_code_from_settings_expires_after_ten_minutes(
    api: httpx.AsyncClient, db_engine: AsyncEngine
) -> None:
    name = new_name()
    await create_account(api, name)
    async with AsyncSession(db_engine, expire_on_commit=False) as session:
        account = await find_account(session, name)
        assert account is not None
        made = datetime.now(UTC) - timedelta(minutes=10, seconds=1)
        code, _ = await set_device_code(session, account.id, made)

    assert (await options_for(api, name, code)).status_code == 401


async def test_a_code_serves_once(api: httpx.AsyncClient, db_engine: AsyncEngine) -> None:
    name = new_name()
    await create_account(api, name)
    code = await give_code(db_engine, name)
    response, _ = await sign_in_with_code(api, name, code)
    assert response.status_code == 201, response.text

    assert (await options_for(api, name, code)).status_code == 401


async def test_an_unknown_name_and_a_wrong_missing_or_expired_code_get_the_same_401(
    api: httpx.AsyncClient, db_engine: AsyncEngine
) -> None:
    name, expired_name, without_code = new_name(), new_name(), new_name()
    for each in (name, expired_name, without_code):
        await create_account(api, each)
    code = await give_code(db_engine, name)
    expired = await give_code(db_engine, expired_name, datetime.now(UTC) - timedelta(hours=2))
    wrong = ("0" if code[0] != "0" else "1") + code[1:]

    answers = [
        await options_for(api, new_name(), code),
        await options_for(api, name, wrong),
        await options_for(api, name, "not a code"),
        await options_for(api, expired_name, expired),
        await options_for(api, without_code, code),
    ]

    assert [answer.status_code for answer in answers] == [401] * 5
    assert len({answer.text for answer in answers}) == 1
    assert (await options_for(api, name, code)).status_code == 200


async def test_a_new_code_replaces_the_last(api: httpx.AsyncClient, db_engine: AsyncEngine) -> None:
    name = new_name()
    await create_account(api, name)
    first = await give_code(db_engine, name)
    second = await give_code(db_engine, name)

    assert (await options_for(api, name, first)).status_code == 401
    assert (await options_for(api, name, second)).status_code == 200


async def test_a_code_replaced_since_the_options_adds_nothing(
    api: httpx.AsyncClient, db_engine: AsyncEngine
) -> None:
    name = new_name()
    signed_in = await create_account(api, name)
    options = await options_for(api, name, await give_code(db_engine, name))
    assert options.status_code == 200, options.text
    await give_code(db_engine, name)

    registration = FakeAuthenticator().register(options.json()["creation"])
    response = await api.post(
        "/api/sign-ins/code", json={"label": "Phone", "registration": registration}
    )

    assert response.status_code == 401, response.text
    assert await is_signed_in(api, signed_in)
    assert await passkey_labels(api, signed_in) == ["This Mac"]


async def test_a_registration_that_does_not_verify_spends_no_code(
    api: httpx.AsyncClient, db_engine: AsyncEngine
) -> None:
    name = new_name()
    signed_in = await create_account(api, name)
    code = await give_code(db_engine, name)

    refused, _ = await sign_in_with_code(api, name, code, FakeAuthenticator(user_verified=False))

    assert refused.status_code == 400, refused.text
    assert await is_signed_in(api, signed_in)
    assert (await sign_in_with_code(api, name, code))[0].status_code == 201


async def test_a_challenge_serves_once_and_only_its_own_ceremony(
    api: httpx.AsyncClient, db_engine: AsyncEngine
) -> None:
    name, passkey = new_name(), FakeAuthenticator()
    signed_in = await create_account(api, name, passkey)
    code_options = (await options_for(api, name, await give_code(db_engine, name))).json()
    settings_options = (await api.post("/api/passkeys/options", headers=bearer(signed_in))).json()

    # A challenge of Settings signs in with no code, and a code's adds no passkey in Settings.
    by_settings = await api.post(
        "/api/sign-ins/code",
        json={
            "label": "Phone",
            "registration": FakeAuthenticator().register(settings_options["creation"]),
        },
    )
    by_code = await api.post(
        "/api/passkeys",
        headers=bearer(signed_in),
        json={
            **await confirmed(api, signed_in, passkey),
            "label": "Phone",
            "registration": FakeAuthenticator().register(code_options["creation"]),
        },
    )
    assert (by_settings.status_code, by_code.status_code) == (400, 400)

    registration = FakeAuthenticator().register(code_options["creation"])
    body = {"label": "Phone", "registration": registration}
    assert (await api.post("/api/sign-ins/code", json=body)).status_code == 201
    assert (await api.post("/api/sign-ins/code", json=body)).status_code == 400


async def test_the_options_name_the_account_and_exclude_its_passkeys(
    api: httpx.AsyncClient, db_engine: AsyncEngine
) -> None:
    name, authenticator = new_name(), FakeAuthenticator()
    await create_account(api, name, authenticator)

    creation = (await options_for(api, name, await give_code(db_engine, name))).json()["creation"]

    assert creation["user"]["name"] == name
    assert [each["id"] for each in creation["excludeCredentials"]] == [
        bytes_to_base64url(authenticator.credential_id)
    ]
    assert creation["authenticatorSelection"]["residentKey"] == "required"
    assert creation["authenticatorSelection"]["userVerification"] == "required"


async def test_the_code_routes_need_the_client_header(api: httpx.AsyncClient) -> None:
    for path, body in [
        ("/api/sign-ins/code/options", {"name": new_name(), "code": "ABCD-EFGH-JKMN-PQRS"}),
        ("/api/sign-ins/code", {"label": "Phone", "registration": {}}),
        ("/api/one-time-codes", {}),
    ]:
        response = await api.post(path, json=body, headers={"X-Requested-With": "another"})
        assert response.status_code == 403, path
