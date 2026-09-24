"""Dependencies that the API's routers share."""

from typing import Annotated

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.accounts.service import find_account
from app.db import SessionDep
from app.errors import ApiError
from app.models import Account

CLIENT_HEADER_VALUE = "saccus"

# Declares the scheme in openapi.json. The dependency below sends the 401 itself.
bearer_token = HTTPBearer(
    scheme_name="AccountToken",
    description="The token from `POST /api/accounts`",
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


async def current_account(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_token)],
    session: SessionDep,
) -> Account:
    """The account whose token the request carries. Any other request gets 401.

    Routes declare `require_client_header` in `dependencies`, which run first.
    """
    if credentials is None:
        raise ApiError("unauthorized", "Send the account token in an Authorization: Bearer header.")
    account = await find_account(session, credentials.credentials)
    if account is None:
        raise ApiError("unauthorized", "The account token is not valid.")
    return account


CurrentAccount = Annotated[Account, Depends(current_account)]
