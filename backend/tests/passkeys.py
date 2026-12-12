"""The browser's steps of each passkey ceremony, with the software authenticator of
evals/authenticator.py."""

from typing import Any

import httpx

from evals.authenticator import FakeAuthenticator
from tests.conftest import bearer


async def confirmation(
    api: httpx.AsyncClient, secret: str, authenticator: FakeAuthenticator
) -> dict[str, Any]:
    """The assertion that confirms a request of the account of `secret` with the passkey, as
    Settings makes it: the options of a confirmation, then the `get()`."""
    options = await api.post("/api/confirmations/options", headers=bearer(secret))
    assert options.status_code == 200, options.text
    return authenticator.assert_(options.json()["request"])


async def confirmed(
    api: httpx.AsyncClient, secret: str, authenticator: FakeAuthenticator | None
) -> dict[str, Any]:
    """A body with the passkey's confirmation, or an empty one for None."""
    if authenticator is None:
        return {}
    return {"confirmation": await confirmation(api, secret, authenticator)}


async def add_passkey(
    api: httpx.AsyncClient,
    secret: str,
    confirm_with: FakeAuthenticator | None,
    authenticator: FakeAuthenticator | None = None,
    *,
    label: str = "This iPhone",
) -> tuple[httpx.Response, FakeAuthenticator]:
    """Add a passkey to the account of `secret`, as Settings does: the confirmation with the
    passkey `confirm_with`, or none for None, the options, the creation, and the request."""
    authenticator = authenticator or FakeAuthenticator()
    body = await confirmed(api, secret, confirm_with)
    options = await api.post("/api/passkeys/options", headers=bearer(secret))
    assert options.status_code == 200, options.text
    body |= {"label": label, "registration": authenticator.register(options.json()["creation"])}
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
