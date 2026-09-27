from fastapi import APIRouter, Depends, Request

from app.db import SessionDep
from app.dependencies import CurrentAccount, UsageRecorder, require_client_header
from app.errors import ApiError, error_responses
from app.llm.embeddings import OpenRouterEmbeddings
from app.search.duplicates import find_duplicates
from app.search.schemas import Duplicates, DuplicatesRequest, DuplicatesResponse

router = APIRouter()


@router.post(
    "/api/items/duplicates",
    responses=error_responses(
        "invalid_request",
        "unauthorized",
        "forbidden",
        "provider_error",
        "provider_timeout",
        "not_configured",
    ),
    dependencies=[Depends(require_client_header)],
)
async def check_duplicates(
    body: DuplicatesRequest,
    request: Request,
    account: CurrentAccount,
    session: SessionDep,
    record_usage: UsageRecorder,
) -> DuplicatesResponse:
    """Find the stored items that unsaved items may duplicate, for a warning.

    The check compares descriptions, not photos, so two identical T-shirts look like duplicates
    too. A stored item without an embedding yet is missed. The embedding request counts in
    `GET /api/usage` when the provider billed it, a failed one included.
    """
    log: dict[str, object] = request.state.log_fields
    log["item_count"] = len(body.items)
    embeddings: OpenRouterEmbeddings = request.app.state.embeddings
    try:
        candidates, usage = await find_duplicates(session, account.id, body.items, embeddings)
    except ApiError as error:
        if error.usage is not None:
            await record_usage("embedding", error.usage, error.code)
        raise
    # After the queries, because a record that fails leaves the session unusable
    if usage is not None:
        await record_usage("embedding", usage, None)
    log["candidate_count"] = sum(map(len, candidates))
    return DuplicatesResponse(
        results=[
            Duplicates(key=item.key, candidates=found)
            for item, found in zip(body.items, candidates, strict=True)
        ]
    )
