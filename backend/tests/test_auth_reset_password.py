"""The command that sets a new password for an account, app/auth/reset_password.py (ADR-0034)."""

from collections.abc import Callable

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from app.auth import reset_password
from app.config import Settings
from tests.commands import run_on
from tests.conftest import TEST_PASSWORD, bearer, create_account, new_name
from tests.helpers import signed_in_secret

pytestmark = pytest.mark.anyio

NEW_PASSWORD = "a new pass phrase"


async def sign_in(api: httpx.AsyncClient, name: str, password: str) -> httpx.Response:
    return await api.post("/api/sign-ins/password", json={"name": name, "password": password})


async def is_signed_in(api: httpx.AsyncClient, secret: str) -> bool:
    return (await api.get("/api/accounts/me", headers=bearer(secret))).status_code == 200


async def test_the_new_password_signs_in_and_every_sign_in_ends(
    api: httpx.AsyncClient,
    db_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    name = new_name()
    secrets = [await create_account(api, name)]
    secrets.append(signed_in_secret(await sign_in(api, name, TEST_PASSWORD)))
    other = await create_account(api)
    # The name is found whatever its case.
    run_on(monkeypatch, reset_password, make_settings(), db_engine, [name.upper()], NEW_PASSWORD)

    assert await reset_password.main() == 0

    assert capsys.readouterr().out == (
        f"Set a new password for {name}. Every device signs in again.\n"
    )
    assert [await is_signed_in(api, secret) for secret in secrets] == [False, False]
    assert await is_signed_in(api, other)
    assert (await sign_in(api, name, TEST_PASSWORD)).status_code == 401
    assert (await sign_in(api, name, NEW_PASSWORD)).status_code == 201


async def test_an_unknown_name_changes_nothing(
    api: httpx.AsyncClient,
    db_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    secret = await create_account(api)
    run_on(monkeypatch, reset_password, make_settings(), db_engine, [new_name()], NEW_PASSWORD)

    assert await reset_password.main() == 1

    assert capsys.readouterr().err == "No account has this name.\n"
    assert await is_signed_in(api, secret)


@pytest.mark.parametrize("password", ["", "x" * 11, "x" * 129])
async def test_a_password_out_of_bounds_changes_nothing(
    api: httpx.AsyncClient,
    db_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    password: str,
) -> None:
    name = new_name()
    secret = await create_account(api, name)
    run_on(monkeypatch, reset_password, make_settings(), db_engine, [name], f"{password}\n")

    assert await reset_password.main() == 1

    assert capsys.readouterr().err == "A password has 12 to 128 characters.\n"
    assert await is_signed_in(api, secret)
    assert (await sign_in(api, name, TEST_PASSWORD)).status_code == 201
