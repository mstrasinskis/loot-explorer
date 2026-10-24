"""Dependencies that the API's routers share."""

import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated

import httpx
from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.service import find_account
from app.config import Settings
from app.crypto import Key, SealError, unwrap_key
from app.db import SessionDep
from app.errors import ApiError, ErrorCode
from app.models import Account
from app.schemas import Usage
from app.usage.service import UsageKind, record_usage

CLIENT_HEADER_VALUE = "loot-explorer"


def get_app_settings(request: Request) -> Settings:
    """The settings that the app was built with."""
    return request.app.state.settings


SettingsDep = Annotated[Settings, Depends(get_app_settings)]


def get_http_client(request: Request) -> httpx.AsyncClient:
    """The app's one HTTP client, from the lifespan in `app/main.py`."""
    return request.app.state.http_client


HttpClientDep = Annotated[httpx.AsyncClient, Depends(get_http_client)]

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
    # Ends the lookup's transaction, so that a route can wait for a model without holding a
    # database connection (ADR-0007). The account stays readable after the commit.
    await session.commit()
    return account


CurrentAccount = Annotated[Account, Depends(current_account)]


async def account_key(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_token)],
    account: CurrentAccount,
) -> Key:
    """The key that seals the account's data, which only its token unwraps (ADR-0028). It lives
    in the request's memory, and in the closures of its background tasks, and nowhere else."""
    if credentials is None:
        raise ApiError("unauthorized", "Send the account token in an Authorization: Bearer header.")
    try:
        return unwrap_key(credentials.credentials, account.id, account.wrapped_key)
    except SealError:
        # Only a changed row can get here, since the token matched its hash.
        raise ApiError("unauthorized", "The account token is not valid.") from None


AccountKey = Annotated[Key, Depends(account_key)]

RecordUsage = Callable[[UsageKind, Usage, ErrorCode | None], Awaitable[None]]


def usage_recorder(request: Request, account: CurrentAccount, session: SessionDep) -> RecordUsage:
    """Record what the provider billed for a request of the current account.

    A record that cannot be written only adds its error to the request log line, so the request
    still gets its result.
    """
    return usage_recorder_for(session, account.id, request.state.log_fields)


def usage_recorder_for(
    session: AsyncSession, account_id: uuid.UUID, log_fields: dict[str, object]
) -> RecordUsage:
    """A recorder of what the provider billed for `account_id`, on `session`, which the MCP
    server binds to a session of its own."""

    async def record(kind: UsageKind, usage: Usage, error_code: ErrorCode | None) -> None:
        try:
            await record_usage(session, account_id, kind, usage, error_code)
        except Exception as error:
            # Only the type, because a database error's message can hold an account ID. The
            # first failure is the one to log, because it leaves the session unusable for the
            # request's later records.
            log_fields.setdefault("usage_record_error", type(error).__name__)

    return record


UsageRecorder = Annotated[RecordUsage, Depends(usage_recorder)]
