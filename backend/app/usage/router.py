from fastapi import APIRouter, Depends

from app.auth.dependencies import CurrentAccount, require_client_header
from app.db import SessionDep
from app.errors import error_responses
from app.usage import service
from app.usage.schemas import UsageResponse

router = APIRouter()


@router.get(
    "/api/usage",
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def read_usage(account: CurrentAccount, session: SessionDep) -> UsageResponse:
    """What the provider billed for the account's requests, failed ones included."""
    return await service.summarize_usage(session, account.id)
