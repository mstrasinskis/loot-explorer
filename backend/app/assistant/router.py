import uuid

from fastapi import APIRouter, Depends, Request
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from app.assistant.agent import run_assistant
from app.assistant.schemas import (
    AssistantRequest,
    AssistantResponse,
    CitedItem,
    Source,
    ToolCall,
)
from app.assistant.tools import ToolContext, Trace
from app.db import SessionmakerDep
from app.dependencies import (
    CurrentAccount,
    RecordUsage,
    SettingsDep,
    UsageRecorder,
    require_client_header,
)
from app.errors import ApiError, ErrorCode, error_responses
from app.knowledge.search import KnowledgeResult
from app.knowledge.store import KnowledgeStoreDep
from app.llm.chat import ChatModelDep
from app.llm.embeddings import EmbeddingsDep
from app.llm.tracing import TracingDep
from app.responses import AsciiJSONResponse
from app.schemas import Usage

router = APIRouter()


@router.post(
    "/api/assistant/messages",
    response_class=AsciiJSONResponse,
    responses=error_responses(
        "invalid_request",
        "unauthorized",
        "forbidden",
        "call_limit_exceeded",
        "invalid_model_output",
        "provider_error",
        "provider_timeout",
        "not_configured",
    ),
    dependencies=[Depends(require_client_header)],
)
async def send_messages(
    body: AssistantRequest,
    request: Request,
    account: CurrentAccount,
    settings: SettingsDep,
    model: ChatModelDep,
    embeddings: EmbeddingsDep,
    store: KnowledgeStoreDep,
    sessionmaker: SessionmakerDep,
    tracing: TracingDep,
    record_usage: UsageRecorder,
) -> AssistantResponse:
    """Ask the assistant, with the conversation so far.

    It answers from the account's catalog and the knowledge base, through its tools, and cites
    the items and the chunks it draws on. A tool's failure is not an error of the request: the
    reply reports it. Each model call and each embedding that the provider billed counts in
    `GET /api/usage`, in a failed request too.
    """
    log: dict[str, object] = request.state.log_fields
    log["message_count"] = len(body.messages)
    trace = Trace()
    context = ToolContext(sessionmaker, account.id, embeddings, store, trace)
    messages: list[BaseMessage] = [
        HumanMessage(message.content) if message.role == "user" else AIMessage(message.content)
        for message in body.messages
    ]
    try:
        answer = await run_assistant(
            model,
            settings,
            context,
            messages,
            # The trace's ID is the request's, the one in X-Request-ID and the request log.
            tracer=None if tracing is None else tracing.tracer(),
            run_id=uuid.UUID(request.state.request_id),
        )
    except ApiError as error:
        await _record_billed(record_usage, trace, error.code)
        _log_run(log, trace)
        error.usage = _sum_usage(trace, settings.chat_model)
        raise
    await _record_billed(record_usage, trace, None)
    _log_run(log, trace)
    log["reply_length"] = len(answer.reply)
    log["asked_question"] = answer.question is not None
    log["dropped_item_ids"] = answer.dropped_item_ids
    log["dropped_chunk_ids"] = answer.dropped_chunk_ids
    return AssistantResponse(
        reply=answer.reply,
        question=answer.question,
        items=[CitedItem(id=item_id, name=trace.items[item_id]) for item_id in answer.item_ids],
        sources=[_source(trace.chunks[chunk_id]) for chunk_id in answer.chunk_ids],
        tool_calls=[
            ToolCall(
                name=call.name,
                arguments=call.arguments,
                status=call.status,
                duration_ms=call.duration_ms,
                summary=call.summary,
            )
            for call in trace.calls
        ],
        usage=_sum_usage(trace, settings.chat_model),
    )


async def _record_billed(
    record_usage: RecordUsage, trace: Trace, error_code: ErrorCode | None
) -> None:
    """Record each call that the provider billed during the run, after the run, because a record
    that fails leaves the session unusable. A row gets the request's error code when the request
    failed, unless its own call failed."""
    for billed in trace.billed:
        await record_usage(billed.kind, billed.usage, billed.error_code or error_code)


def _log_run(log: dict[str, object], trace: Trace) -> None:
    log["model_call_count"] = trace.model_calls
    log["tool_call_count"] = len(trace.calls)


def _sum_usage(trace: Trace, model: str) -> Usage | None:
    """What the run billed in all, under the chat model's name, or None when nothing was billed."""
    usages = [billed.usage for billed in trace.billed]
    if not usages:
        return None
    return Usage(
        model=model,
        prompt_tokens=sum(usage.prompt_tokens for usage in usages),
        completion_tokens=sum(usage.completion_tokens for usage in usages),
        total_tokens=sum(usage.total_tokens for usage in usages),
        # Each usage has six decimals, and adding floats puts noise below them.
        cost_cents=round(sum(usage.cost_cents for usage in usages), 6),
    )


def _source(chunk: KnowledgeResult) -> Source:
    return Source(
        chunk_id=chunk.chunk_id,
        document_path=chunk.document_path,
        title=chunk.title,
        section_path=chunk.section_path,
    )
