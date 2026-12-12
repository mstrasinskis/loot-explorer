"""The command that prints a recovery code for an account, app/auth/recovery_code.py (ADR-0043)."""

import re
from collections.abc import Callable

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from app.auth import recovery_code
from app.config import Settings
from tests.commands import run_on
from tests.conftest import bearer, create_account, new_name
from tests.passkeys import sign_in_with_code

pytestmark = pytest.mark.anyio

PRINTED = re.compile(
    r"A recovery code for (?P<name>\S+), which lives an hour: "
    r"(?P<code>[0-9A-HJKMNP-TV-Z]{4}(?:-[0-9A-HJKMNP-TV-Z]{4}){3})\n"
)


async def is_signed_in(api: httpx.AsyncClient, secret: str) -> bool:
    return (await api.get("/api/accounts/me", headers=bearer(secret))).status_code == 200


async def test_the_printed_code_signs_a_device_in_and_printing_it_ends_no_sign_in(
    api: httpx.AsyncClient,
    db_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    name = new_name()
    signed_in = await create_account(api, name)
    # The name is found whatever its case.
    run_on(monkeypatch, recovery_code, make_settings(), db_engine, [name.upper()], "")

    assert await recovery_code.main() == 0

    printed = PRINTED.match(capsys.readouterr().out)
    assert printed is not None
    assert printed["name"] == name
    assert await is_signed_in(api, signed_in)
    response, _ = await sign_in_with_code(api, name, printed["code"])
    assert response.status_code == 201, response.text


async def test_an_unknown_name_prints_no_code(
    api: httpx.AsyncClient,
    db_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    await create_account(api)
    run_on(monkeypatch, recovery_code, make_settings(), db_engine, [new_name()], "")

    assert await recovery_code.main() == 1

    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", "No account has this name.\n")
