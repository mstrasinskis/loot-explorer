"""The dependencies that guard every route: the client header, the sign-in that the request's
Bearer secret opens, its account and the key that seals the account's data, and the limit of the
wrong passwords (ADR-0028, ADR-0034)."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth.accounts import Credential, find_credential
from app.auth.keys import instance_wrapping_key, unwrap_account_key
from app.auth.passwords import PasswordGuesses, SignInChecks
from app.crypto import Key, SealError
from app.db import SessionDep
from app.errors import ApiError
from app.models import Account

CLIENT_HEADER_VALUE = "loot-explorer"


# Declares the scheme in openapi.json. The dependency below sends the 401 itself.
bearer_token = HTTPBearer(
    scheme_name="SignIn",
    description="The secret of a sign-in, which the password or a passkey opened",
    auto_error=False,
)


def require_client_header(
    x_requested_with: Annotated[
        str | None,
        Header(description=f"Must be `{CLIENT_HEADER_VALUE}`. Requests without it get 403."),
    ] = None,
) -> None:
    # A custom header makes the browser send a CORS preflight, which nothing admits, since the
    # API allows no other origin, so other sites cannot post forms here and spend the credits.
    if x_requested_with != CLIENT_HEADER_VALUE:
        raise ApiError("forbidden", f"Send the X-Requested-With: {CLIENT_HEADER_VALUE} header.")


async def current_credential(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_token)],
    session: SessionDep,
) -> Credential:
    """The sign-in that the request carries, with its account. Any other request gets 401.

    Routes declare `require_client_header` in `dependencies`, which run first.
    """
    if credentials is None:
        raise ApiError(
            "unauthorized", "Send the sign-in's secret in an Authorization: Bearer header."
        )
    credential = await find_credential(session, credentials.credentials, datetime.now(UTC))
    if credential is None:
        raise ApiError("unauthorized", "The sign-in is not valid. Sign in again.")
    # Ends the lookup's transaction, so that a route can wait for a model without holding a
    # database connection (ADR-0033). The rows stay readable after the commit.
    await session.commit()
    return credential


CurrentCredential = Annotated[Credential, Depends(current_credential)]


async def current_account(credential: CurrentCredential) -> Account:
    """The account whose sign-in the request carries. Any other request gets 401."""
    return credential.account


CurrentAccount = Annotated[Account, Depends(current_account)]


async def account_key(request: Request, account: CurrentAccount) -> Key:
    """The key that seals the account's data, which the instance's key unwraps from
    `accounts.wrapped_key` (ADR-0028, ADR-0034). It lives in the request's memory, and in the
    closures of its background tasks, and nowhere else."""
    wrapping = instance_wrapping_key(request.app.state.settings)
    try:
        return unwrap_account_key(wrapping, account.id, account.wrapped_key)
    except SealError:
        # Only a changed row can get here, since a start checks the key.
        raise ApiError("unauthorized", "The sign-in is not valid. Sign in again.") from None


AccountKey = Annotated[Key, Depends(account_key)]


def get_password_guesses(request: Request) -> PasswordGuesses:
    """The app's one count of the wrong passwords, from `create_app()`."""
    return request.app.state.password_guesses


PasswordGuessesDep = Annotated[PasswordGuesses, Depends(get_password_guesses)]


def get_sign_in_checks(request: Request) -> SignInChecks:
    """The app's one cap of the sign-ins with a password checked at once, from `create_app()`."""
    return request.app.state.sign_in_checks


SignInChecksDep = Annotated[SignInChecks, Depends(get_sign_in_checks)]
