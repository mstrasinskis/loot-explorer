"""Dependencies that the API's routers share. Those that guard the routes, the client header,
the credential and the account key, are in `app/auth/dependencies.py`."""

from collections.abc import Awaitable, Callable
from typing import Annotated

import httpx
from fastapi import Depends, Request

from app.auth.dependencies import CurrentAccount
from app.config import Settings
from app.db import SessionDep
from app.errors import ErrorCode
from app.schemas import Usage
from app.usage.service import UsageKind, record_usage


def get_app_settings(request: Request) -> Settings:
    """The settings that the app was built with."""
    return request.app.state.settings


SettingsDep = Annotated[Settings, Depends(get_app_settings)]


def get_http_client(request: Request) -> httpx.AsyncClient:
    """The app's one HTTP client, from the lifespan in `app/main.py`."""
    return request.app.state.http_client


HttpClientDep = Annotated[httpx.AsyncClient, Depends(get_http_client)]

RecordUsage = Callable[[UsageKind, Usage, ErrorCode | None], Awaitable[None]]


def usage_recorder(request: Request, account: CurrentAccount, session: SessionDep) -> RecordUsage:
    """Record what the provider billed for a request of the current account.

    A record that cannot be written only adds its error to the request log line, so the request
    still gets its result.
    """

    async def record(kind: UsageKind, usage: Usage, error_code: ErrorCode | None) -> None:
        try:
            await record_usage(session, account.id, kind, usage, error_code)
        except Exception as error:
            # Only the type, because a database error's message can hold an account ID. The
            # first failure is the one to log, because it leaves the session unusable for the
            # request's later records.
            request.state.log_fields.setdefault("usage_record_error", type(error).__name__)

    return record


UsageRecorder = Annotated[RecordUsage, Depends(usage_recorder)]
