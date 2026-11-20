"""The dependencies that guard every route: the client header, the credential that the
request's Bearer secret opens, its account and the key that seals the account's data, and the
confirmation that a change of the catalog's keys needs from a sign-in (ADR-0006, ADR-0028,
ADR-0030, ADR-0031)."""

from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.accounts import Credential, find_credential
from app.auth.keys import unwrap_key
from app.auth.passkeys import verify_confirmation
from app.auth.sign_ins import unwrap_sign_in_key
from app.config import Settings
from app.crypto import Key, SealError
from app.db import SessionDep
from app.errors import ApiError
from app.models import Account

CLIENT_HEADER_VALUE = "loot-explorer"


# Declares the scheme in openapi.json. The dependency below sends the 401 itself.
bearer_token = HTTPBearer(
    scheme_name="AccountToken",
    description="The account's token, or the secret of a sign-in that a passkey opened",
    auto_error=False,
)


def require_client_header(
    x_requested_with: Annotated[
        str | None,
        Header(description=f"Must be `{CLIENT_HEADER_VALUE}`. Requests without it get 403."),
    ] = None,
) -> None:
    # A custom header makes the browser send a CORS preflight, which the allowlist rejects,
    # so other sites cannot post forms here and spend the OpenRouter credits.
    if x_requested_with != CLIENT_HEADER_VALUE:
        raise ApiError("forbidden", f"Send the X-Requested-With: {CLIENT_HEADER_VALUE} header.")


async def current_credential(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_token)],
    session: SessionDep,
) -> Credential:
    """The account whose token or sign-in the request carries, with the sign-in when it is one.
    Any other request gets 401.

    Routes declare `require_client_header` in `dependencies`, which run first.
    """
    if credentials is None:
        raise ApiError("unauthorized", "Send the account token in an Authorization: Bearer header.")
    credential = await find_credential(session, credentials.credentials, datetime.now(UTC))
    if credential is None:
        raise ApiError("unauthorized", "The account token is not valid.")
    # Ends the lookup's transaction, so that a route can wait for a model without holding a
    # database connection (ADR-0033). The rows stay readable after the commit.
    await session.commit()
    return credential


CurrentCredential = Annotated[Credential, Depends(current_credential)]


async def current_account(credential: CurrentCredential) -> Account:
    """The account whose token or sign-in the request carries. Any other request gets 401."""
    return credential.account


CurrentAccount = Annotated[Account, Depends(current_account)]


async def account_key(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_token)],
    credential: CurrentCredential,
) -> Key:
    """The key that seals the account's data, which only its credentials unwrap: the token from
    `accounts.wrapped_key`, a sign-in's secret from its own row (ADR-0028, ADR-0030). It lives in
    the request's memory, and in the closures of its background tasks, and nowhere else."""
    if credentials is None:
        raise ApiError("unauthorized", "Send the account token in an Authorization: Bearer header.")
    secret, account = credentials.credentials, credential.account
    try:
        if credential.sign_in is None:
            if account.wrapped_key is None:
                # The token's hash found the account, so its wrapping is there.
                raise SealError("The account has no token.")
            return unwrap_key(secret, account.id, account.wrapped_key)
        return unwrap_sign_in_key(secret, credential.sign_in)
    except SealError:
        # Only a changed row can get here, since the secret matched its hash.
        raise ApiError("unauthorized", "The account token is not valid.") from None


AccountKey = Annotated[Key, Depends(account_key)]


async def confirm(
    session: AsyncSession,
    settings: Settings,
    credential: Credential,
    confirmation: dict[str, Any] | None,
    now: datetime,
) -> None:
    """The check that the routes which change the keys of the catalog run first: the token's
    making and removal, a passkey's adding and removal, and the catalog's deletion (ADR-0031). A
    request with the token needs nothing: the token is the key of last resort. A request from a
    sign-in, a device's secret for 30 days, confirms with a passkey of the catalog, an assertion
    over the options of `POST /api/passkeys/confirmations/options`, spent once, so that a leaked
    sign-in cannot take the catalog's keys; without one, 403 `confirmation_required`."""
    if credential.sign_in is None:
        return
    if confirmation is None:
        raise ApiError("confirmation_required", "Confirm this with a passkey of the catalog.")
    await verify_confirmation(session, settings, credential.account, confirmation, now)
