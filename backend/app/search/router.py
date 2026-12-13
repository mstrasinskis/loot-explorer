from fastapi import APIRouter, Depends, Request

from app.auth.dependencies import CurrentAccount, require_client_header
from app.db import SessionDep
from app.dependencies import UsageRecorder
from app.errors import ApiError, error_responses
from app.llm.embeddings import EmbeddingsDep
from app.request_limit import within_request_limit
from app.search.duplicates import find_duplicates
from app.search.schemas import Duplicates, DuplicatesRequest, DuplicatesResponse

router = APIRouter()


@router.post(
    "/api/items/duplicates",
    responses=error_responses(
        "invalid_request",
        "unauthorized",
        "forbidden",
        "rate_limited",
        "provider_error",
        "provider_timeout",
        "out_of_credit",
        "not_configured",
    ),
    dependencies=[Depends(require_client_header), Depends(within_request_limit)],
)
async def check_duplicates(
    body: DuplicatesRequest,
    request: Request,
    account: CurrentAccount,
    session: SessionDep,
    embeddings: EmbeddingsDep,
    record_usage: UsageRecorder,
) -> DuplicatesResponse:
    """Find the stored items that unsaved items may duplicate, for a warning.

    The check compares the items' text, not their photos, so two identical T-shirts look like
    duplicates too. A stored item without an embedding yet is missed. The embedding request counts in
    `GET /api/usage` when the provider billed it, a failed one included, and the answer gives its
    usage, which the capture review adds to what the capture cost.
    """
    log: dict[str, object] = request.state.log_fields
    log["item_count"] = len(body.items)
    # The record comes after the queries, because a record that fails leaves the session unusable.
    try:
        candidates, usage = await find_duplicates(session, account.id, body.items, embeddings)
    except ApiError as error:
        if error.usage is not None:
            await record_usage("embedding", error.usage, error.code)
        raise
    if usage is not None:
        await record_usage("embedding", usage, None)
    log["candidate_count"] = sum(map(len, candidates))
    return DuplicatesResponse(
        results=[
            Duplicates(key=item.key, candidates=found)
            for item, found in zip(body.items, candidates, strict=True)
        ],
        usage=usage,
    )
