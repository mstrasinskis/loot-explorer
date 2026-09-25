import asyncio
from collections.abc import Awaitable
from dataclasses import dataclass

from fastapi import APIRouter, Depends, Request

from app.db import SessionDep
from app.dependencies import CurrentAccount, UsageRecorder, require_client_header
from app.errors import ApiError, ErrorCode, error_responses
from app.llm.embeddings import OpenRouterEmbeddings
from app.schemas import Usage
from app.search.catalog import search_catalog
from app.search.query import CatalogQuery, QueryAnalyzer
from app.search.schemas import SearchRequest, SearchResponse

router = APIRouter()


@dataclass(frozen=True)
class _Call[T]:
    """A model call that the search goes on without: its result, or None when it failed."""

    result: T | None
    usage: Usage | None
    error: ErrorCode | None


async def _call[T](call: Awaitable[tuple[T, Usage | None]]) -> _Call[T]:
    try:
        result, usage = await call
    except ApiError as error:
        return _Call(None, error.usage, error.code)
    return _Call(result, usage, None)


@router.post(
    "/api/search",
    responses=error_responses("invalid_request", "unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def search_items(
    body: SearchRequest,
    request: Request,
    account: CurrentAccount,
    session: SessionDep,
    record_usage: UsageRecorder,
) -> SearchResponse:
    """Search the account's items.

    No provider failure fails a search. Without the analysis, the search uses the raw query, and
    without the query's embedding, it skips the vector channel. Each call that the provider
    billed counts in `GET /api/usage`.
    """
    log: dict[str, object] = request.state.log_fields
    log["query_length"] = len(body.query)
    analyzer: QueryAnalyzer = request.app.state.query_analyzer
    embeddings: OpenRouterEmbeddings = request.app.state.embeddings
    # The vector channel embeds the raw query, so the two calls need not wait for each other.
    analysis, embedding = await asyncio.gather(
        _call(analyzer.analyze(body.query)),
        _call(embeddings.embed([body.query], input_type="query")),
    )
    query = analysis.result or CatalogQuery.text_only(body.query)
    vector = embedding.result[0] if embedding.result else None
    result = await search_catalog(session, account.id, query, vector)
    if analysis.error is not None:
        log["analysis_error"] = analysis.error
    if embedding.error is not None:
        log["embedding_error"] = embedding.error
    # After the search, because a record that fails leaves the session unusable
    if analysis.usage is not None:
        await record_usage("query_analysis", analysis.usage, analysis.error)
    if embedding.usage is not None:
        await record_usage("embedding", embedding.usage, embedding.error)
    log["result_count"] = len(result.item_ids)
    return SearchResponse(item_ids=result.item_ids, query=result.query if analysis.result else None)
