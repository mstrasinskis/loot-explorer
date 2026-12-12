"""The browser's steps of each passkey ceremony, with the software authenticator of
evals/authenticator.py."""

from typing import Any

import httpx

from evals.authenticator import FakeAuthenticator
from tests.conftest import TEST_PASSWORD, bearer


async def add_passkey(
    api: httpx.AsyncClient,
    secret: str,
    authenticator: FakeAuthenticator | None = None,
    *,
    label: str = "This Mac",
    password: str | None = TEST_PASSWORD,
) -> tuple[httpx.Response, FakeAuthenticator]:
    """Add a passkey to the account of `secret`, as Settings does: the options, the creation, and
    the request with the account's password, or without one for None."""
    authenticator = authenticator or FakeAuthenticator()
    options = await api.post("/api/passkeys/options", headers=bearer(secret))
    assert options.status_code == 200, options.text
    body: dict[str, Any] = {
        "label": label,
        "registration": authenticator.register(options.json()["creation"]),
    }
    if password is not None:
        body["password"] = password
    return await api.post("/api/passkeys", json=body, headers=bearer(secret)), authenticator


async def sign_in_with(api: httpx.AsyncClient, authenticator: FakeAuthenticator) -> httpx.Response:
    """Sign in with the passkey, as the start screen does: the options, then the `get()`."""
    options = await api.post("/api/sign-ins/options")
    assert options.status_code == 200, options.text
    body = {"assertion": authenticator.assert_(options.json()["request"])}
    return await api.post("/api/sign-ins", json=body)


async def sign_in_with_code(
    api: httpx.AsyncClient,
    name: str,
    code: str,
    authenticator: FakeAuthenticator | None = None,
    *,
    label: str = "This iPhone",
) -> tuple[httpx.Response, FakeAuthenticator]:
    """Sign in with a one-time code, as the start screen's *Use a code* does: the options with
    the name and the code, the creation, then the request with the passkey's label."""
    authenticator = authenticator or FakeAuthenticator()
    options = await api.post("/api/sign-ins/code/options", json={"name": name, "code": code})
    assert options.status_code == 200, options.text
    body = {"label": label, "registration": authenticator.register(options.json()["creation"])}
    return await api.post("/api/sign-ins/code", json=body), authenticator


async def reset_with(
    api: httpx.AsyncClient, authenticator: FakeAuthenticator, new_password: str
) -> httpx.Response:
    """Set a new password with the passkey, as the start screen's *Forgot password?* does: the
    options of a reset, then the `get()` with the new password."""
    options = await api.post("/api/password-resets/options")
    assert options.status_code == 200, options.text
    body = {
        "assertion": authenticator.assert_(options.json()["request"]),
        "newPassword": new_password,
    }
    return await api.post("/api/password-resets", json=body)
