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
from app.assistant.tools import ToolContext, Trace, record_billed, sum_usage
from app.assistant.weather import WeatherClient
from app.db import SessionmakerDep
from app.dependencies import (
    CurrentAccount,
    HttpClientDep,
    SettingsDep,
    UsageRecorder,
    require_client_header,
)
from app.errors import ApiError, error_responses
from app.knowledge.store import KnowledgeStoreDep
from app.llm.chat import ChatModelDep
from app.llm.embeddings import EmbeddingsDep
from app.llm.tracing import TracingDep
from app.responses import AsciiJSONResponse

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
    http_client: HttpClientDep,
    sessionmaker: SessionmakerDep,
    tracing: TracingDep,
    record_usage: UsageRecorder,
) -> AssistantResponse:
    """Ask the assistant, with the conversation so far.

    It answers from the account's catalog and the knowledge base, through its tools, and cites
    the items and the chunks it draws on. A tool's failure is not an error of the request: the
    reply reports it. Each model call and each embedding that the provider billed counts in
    `GET /api/usage`, in a failed request too.

    For what to wear, the weather tool reads the forecast at `location`, the person's own, when
    the question names no place, and `today` lets the assistant resolve "tomorrow". Nothing
    stores or logs the location. Without one, when the question names no place, the reply asks
    for it and `needsLocation` is true.

    A request to declutter a part of the catalog, such as a category, gets that part in `items`
    and `offersDecluttering` true: the app then offers a run of `POST /api/decluttering/analysis`
    on their IDs.
    """
    log: dict[str, object] = request.state.log_fields
    log["message_count"] = len(body.messages)
    trace = Trace()
    context = ToolContext(
        sessionmaker,
        account.id,
        embeddings,
        store,
        trace,
        WeatherClient(http_client),
        location=body.location,
    )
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
            today=body.today,
        )
    except ApiError as error:
        await record_billed(record_usage, trace, error.code)
        _log_run(log, trace)
        error.usage = sum_usage(trace, settings.chat_model)
        raise
    await record_billed(record_usage, trace, None)
    _log_run(log, trace)
    log["reply_length"] = len(answer.reply)
    log["asked_question"] = answer.question is not None
    log["dropped_item_ids"] = answer.dropped_item_ids
    log["dropped_chunk_ids"] = answer.dropped_chunk_ids
    log["needs_location"] = trace.needs_location
    log["offers_decluttering"] = answer.offers_decluttering
    return AssistantResponse(
        reply=answer.reply,
        question=answer.question,
        items=[CitedItem(id=item_id, name=trace.items[item_id]) for item_id in answer.item_ids],
        sources=[
            Source.model_validate(trace.chunks[chunk_id], from_attributes=True)
            for chunk_id in answer.chunk_ids
        ],
        tool_calls=[ToolCall.model_validate(call, from_attributes=True) for call in trace.calls],
        usage=sum_usage(trace, settings.chat_model),
        needs_location=trace.needs_location,
        offers_decluttering=answer.offers_decluttering,
    )


def _log_run(log: dict[str, object], trace: Trace) -> None:
    log["model_call_count"] = trace.model_calls
    log["tool_call_count"] = len(trace.calls)
