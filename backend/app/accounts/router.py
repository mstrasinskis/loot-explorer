from fastapi import APIRouter, Depends

from app.accounts import service
from app.accounts.schemas import AccountResponse, CreateAccountResponse
from app.catalog.service import count_items
from app.db import SessionDep
from app.dependencies import CurrentAccount, require_client_header
from app.errors import error_responses
from app.schemas import unix_ms

router = APIRouter()


@router.post(
    "/api/accounts",
    status_code=201,
    responses=error_responses("forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def create_account(session: SessionDep) -> CreateAccountResponse:
    """Create an account. It needs no token, and its response holds the new one."""
    account, token = await service.create_account(session)
    return CreateAccountResponse(token=token, created_at=unix_ms(account.created_at))


@router.get(
    "/api/accounts/me",
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def read_account(account: CurrentAccount, session: SessionDep) -> AccountResponse:
    """The account that the token belongs to."""
    return AccountResponse(
        created_at=unix_ms(account.created_at),
        item_count=await count_items(session, account.id),
    )
