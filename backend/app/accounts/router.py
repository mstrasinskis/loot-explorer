from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts import service
from app.accounts.schemas import (
    AccountResponse,
    CreateAccountRequest,
    CreateAccountResponse,
    UpdateAccountRequest,
)
from app.catalog.photo_deletions import delete_queued_photos
from app.catalog.photos import PhotoStoreDep
from app.catalog.service import count_items
from app.db import SessionDep, SessionmakerDep
from app.dependencies import CurrentAccount, SettingsDep, require_client_header
from app.errors import ApiError, error_responses
from app.models import Account
from app.schemas import unix_ms

router = APIRouter()


@router.post(
    "/api/accounts",
    status_code=201,
    responses=error_responses("invalid_request", "forbidden", "invalid_signup_password"),
    dependencies=[Depends(require_client_header)],
)
async def create_account(
    settings: SettingsDep, session: SessionDep, body: CreateAccountRequest | None = None
) -> CreateAccountResponse:
    """Create an account. It needs no token, and its response holds the new one.

    A server with a sign-up password creates an account only for a request that sends it, and
    answers any other with 403 `invalid_signup_password`.
    """
    given = body.signup_password if body else None
    if not service.signup_password_matches(settings.signup_password, given):
        message = (
            "Send the sign-up password." if given is None else "The sign-up password is wrong."
        )
        raise ApiError("invalid_signup_password", message)
    account, token = await service.create_account(session)
    return CreateAccountResponse(token=token, created_at=unix_ms(account.created_at))


@router.get(
    "/api/accounts/me",
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def read_account(account: CurrentAccount, session: SessionDep) -> AccountResponse:
    """The account that the token belongs to."""
    return await _account_response(account, session)


@router.patch(
    "/api/accounts/me",
    responses=error_responses("invalid_request", "unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def update_account(
    body: UpdateAccountRequest, account: CurrentAccount, session: SessionDep
) -> AccountResponse:
    """Switch the MCP server for the account.

    On, the server at `/mcp` serves the catalog to the AI assistants that send the account's
    token. Off, the default, it answers them 403 `forbidden`.
    """
    account.mcp_enabled = body.mcp_enabled
    await session.commit()
    return await _account_response(account, session)


async def _account_response(account: Account, session: AsyncSession) -> AccountResponse:
    return AccountResponse(
        created_at=unix_ms(account.created_at),
        item_count=await count_items(session, account.id),
        mcp_enabled=account.mcp_enabled,
    )


@router.delete(
    "/api/accounts/me",
    status_code=204,
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def delete_account(
    account: CurrentAccount,
    session: SessionDep,
    photos: PhotoStoreDep,
    background_tasks: BackgroundTasks,
    open_session: SessionmakerDep,
) -> None:
    """Delete the account with its items, photos, embedding entries and usage records.

    The token stops working at once. There is no way back.
    """
    await service.delete_account(session, account.id)
    background_tasks.add_task(delete_queued_photos, open_session, photos, account.id)
