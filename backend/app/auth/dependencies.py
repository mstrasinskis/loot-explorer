"""The dependencies that guard every route: the client header, the sign-in that the request's
Bearer secret or cookie opens, its account, and the limit of the wrong passwords (ADR-0034)."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Header, Request
from fastapi.security import APIKeyCookie, HTTPAuthorizationCredentials, HTTPBearer

from app.auth.accounts import Credential, find_credential
from app.auth.cookie import SIGN_IN_COOKIE
from app.auth.passwords import PasswordGuesses, SignInChecks
from app.db import SessionDep
from app.errors import ApiError
from app.models import Account

CLIENT_HEADER_VALUE = "loot-explorer"


# Declare the two schemes in openapi.json. The dependency below sends the 401 itself.
bearer_token = HTTPBearer(
    scheme_name="SignIn",
    description="The secret of a sign-in, which the password or a passkey opened, as a script "
    "sends it. It wins over the cookie.",
    auto_error=False,
)
cookie_token = APIKeyCookie(
    name=SIGN_IN_COOKIE,
    scheme_name="SignInCookie",
    description="The secret of a sign-in, in the HttpOnly cookie that the sign-in's response set, "
    "as the browser sends it",
    auto_error=False,
)


def require_client_header(
    x_requested_with: Annotated[
        str | None,
        Header(description=f"Must be `{CLIENT_HEADER_VALUE}`. Requests without it get 403."),
    ] = None,
) -> None:
    # A custom header makes the browser send a CORS preflight, which nothing admits, since the
    # API allows no other origin, so other sites cannot post forms here with the sign-in's
    # cookie and spend the credits.
    if x_requested_with != CLIENT_HEADER_VALUE:
        raise ApiError("forbidden", f"Send the X-Requested-With: {CLIENT_HEADER_VALUE} header.")


async def current_credential(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_token)],
    cookie: Annotated[str | None, Depends(cookie_token)],
    session: SessionDep,
) -> Credential:
    """The sign-in that the request carries, in its Bearer header, or else in its cookie, with
    its account. Any other request gets 401.

    Routes declare `require_client_header` in `dependencies`, which run first.
    """
    secret = credentials.credentials if credentials is not None else cookie
    if secret is None:
        raise ApiError(
            "unauthorized",
            "Send the sign-in's cookie, or its secret in an Authorization: Bearer header.",
        )
    credential = await find_credential(session, secret, datetime.now(UTC))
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


def get_password_guesses(request: Request) -> PasswordGuesses:
    """The app's one count of the wrong passwords, from `create_app()`."""
    return request.app.state.password_guesses


PasswordGuessesDep = Annotated[PasswordGuesses, Depends(get_password_guesses)]


def get_sign_in_checks(request: Request) -> SignInChecks:
    """The app's one cap of the sign-ins with a password checked at once, from `create_app()`."""
    return request.app.state.sign_in_checks


SignInChecksDep = Annotated[SignInChecks, Depends(get_sign_in_checks)]
