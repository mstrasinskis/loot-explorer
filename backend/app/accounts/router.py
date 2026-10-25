from fastapi import APIRouter, BackgroundTasks, Depends

from app.accounts import service
from app.accounts.schemas import (
    AccountResponse,
    CreateAccountRequest,
    CreateAccountResponse,
    TokenResponse,
)
from app.catalog.photo_deletions import delete_queued_photos
from app.catalog.photos import PhotoStoreDep
from app.catalog.service import count_items
from app.db import SessionDep, SessionmakerDep
from app.dependencies import (
    AccountKey,
    CurrentAccount,
    CurrentCredential,
    SettingsDep,
    require_client_header,
)
from app.errors import ApiError, error_responses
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
async def read_account(credential: CurrentCredential, session: SessionDep) -> AccountResponse:
    """The account that the token or the sign-in belongs to."""
    return AccountResponse(
        created_at=unix_ms(credential.account.created_at),
        item_count=await count_items(session, credential.account.id),
        signed_in_by="token" if credential.sign_in is None else "passkey",
    )


@router.post(
    "/api/accounts/me/token",
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def replace_token(
    account: CurrentAccount, key: AccountKey, session: SessionDep
) -> TokenResponse:
    """Replace the account's token with a new one, which seals the same account key, so no data
    changes. Only this response holds it. The old token stops working at once, on every device,
    and the passkeys and the sign-ins stay: a leaked token is replaced, not the account.
    """
    return TokenResponse(token=await service.replace_token(session, account, key))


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
    """Delete the account with its key, items, notes, photos, vectors, sessions and usage records.

    The token stops working at once. There is no way back.
    """
    await service.delete_account(session, account.id)
    background_tasks.add_task(delete_queued_photos, open_session, photos, account.id)
