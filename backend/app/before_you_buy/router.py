"""The routes of Before you buy: the recognition of the things in a photo that one could buy, and
the sessions, in which the agent talks the purchase of one of them over with the person."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.assistant.tools import ToolContext, Trace, record_billed, sum_usage
from app.assistant.weather import WeatherClient
from app.auth.dependencies import CurrentAccount, current_account, require_client_header
from app.before_you_buy.agent import OPENING, BeforeYouBuyModelDep
from app.before_you_buy.schemas import (
    BeforeYouBuyClose,
    BeforeYouBuyMessageInput,
    BeforeYouBuySession,
    BeforeYouBuySessionResult,
    BeforeYouBuySessionStart,
    BeforeYouBuyTurn,
    BeforeYouBuyTurnResult,
    decode_photo,
)
from app.before_you_buy.sessions import (
    append_turn,
    close_session,
    find_session,
    find_similar,
    new_session,
    run_session_turn,
    session_messages,
    session_response,
)
from app.before_you_buy.thing import BeforeYouBuyThing
from app.catalog.photos import make_thumbnail
from app.db import SessionDep, SessionmakerDep
from app.dependencies import HttpClientDep, RecordUsage, SettingsDep, UsageRecorder
from app.disconnect import ClientLeft, watching_the_client
from app.errors import ApiError, FieldError, error_responses, invalid_request
from app.knowledge.store import KnowledgeStoreDep
from app.llm.chat import ChatModel
from app.llm.embeddings import EmbeddingsDep
from app.llm.tracing import Tracing, TracingDep
from app.recognition.output_schema import BEFORE_YOU_BUY_OUTPUT_SCHEMA
from app.recognition.prompt import build_before_you_buy_prompt
from app.recognition.schemas import RecognizeResponse
from app.recognition.service import recognize_image
from app.request_limit import within_request_limit
from app.responses import AsciiJSONResponse
from app.schemas import Usage
from app.uploads import ImageUpload, detect_image_type, read_image

router = APIRouter()

SessionId = Annotated[uuid.UUID, Path(description="The session's ID")]

# The errors of a turn's run, and of the model that is not there without a key
TURN_ERRORS = (
    "call_limit_exceeded",
    "invalid_model_output",
    "provider_error",
    "provider_timeout",
    "out_of_credit",
    "not_configured",
)


@router.post(
    "/api/before-you-buy/recognize",
    response_class=AsciiJSONResponse,
    responses=error_responses(
        "invalid_request",
        "unauthorized",
        "forbidden",
        "rate_limited",
        "unsupported_image",
        "image_too_large",
        "sensitive_content",
        "low_confidence",
        "unsupported_content",
        "invalid_model_output",
        "provider_error",
        "provider_timeout",
        "out_of_credit",
        "not_configured",
    ),
    dependencies=[
        Depends(require_client_header),
        Depends(current_account),
        Depends(within_request_limit),
    ],
)
async def recognize_before_you_buy(
    request: Request,
    image: ImageUpload,
    settings: SettingsDep,
    http_client: HttpClientDep,
    record_usage: UsageRecorder,
) -> RecognizeResponse:
    """Recognize the things in a photo that one could buy: on a shelf, in a shop window or on a
    screen. The answer has the shape of `POST /api/recognize`'s, from the same model with a
    prompt of its own, and each price is the one on a tag or the screen when the photo shows it.
    Each request that the provider billed, a failed one included, counts in `GET /api/usage`.
    """
    log: dict[str, object] = request.state.log_fields
    log["model"] = settings.recognition_model
    data, mime_type = await read_image(image, settings.max_upload_bytes, log)
    try:
        recognition = await recognize_image(
            http_client,
            settings,
            settings.recognition_model,
            data,
            mime_type,
            log,
            prompt=build_before_you_buy_prompt(),
            output_schema=BEFORE_YOU_BUY_OUTPUT_SCHEMA,
        )
    except ApiError as error:
        if error.usage is not None:
            await record_usage("recognition", error.usage, error.code)
        raise
    if recognition.usage is not None:
        await record_usage("recognition", recognition.usage, None)
    return RecognizeResponse(items=recognition.items, usage=recognition.usage)


async def _thumbnail(photo: str) -> bytes:
    """The thumbnail of the thing's crop. A photo that is not a supported image gets 415, and
    one over the pixel limit 413."""
    data = decode_photo(photo)
    if detect_image_type(data) is None:
        raise ApiError("unsupported_image", "The photo is not a JPEG, PNG, WebP or GIF file.")
    return await make_thumbnail(data)


async def _session(
    session: AsyncSession, account_id: uuid.UUID, session_id: uuid.UUID
) -> models.BeforeYouBuySession:
    stored = await find_session(session, account_id, session_id)
    if stored is None:
        raise ApiError("not_found", "No session has this ID.")
    return stored


async def _turn(
    request: Request,
    stored: models.BeforeYouBuySession,
    text: str,
    context: ToolContext,
    *,
    session: AsyncSession,
    settings: SettingsDep,
    model: ChatModel,
    tracing: Tracing | None,
    record_usage: RecordUsage,
) -> tuple[BeforeYouBuyTurn, Usage | None]:
    """Run a turn on the session, record what the request billed, log it, and store the turn
    with what the request billed, adding a new session with it. Raises ApiError as the run
    does, with what the failed request billed on the error, and ClientLeft, storing nothing,
    when the client left before the turn's last model call."""
    log: dict[str, object] = request.state.log_fields
    log["model"] = model.id
    # The turns before this one
    log["turn_count"] = len(session_messages(stored))
    trace = context.trace
    now = datetime.now(UTC)
    try:
        async with watching_the_client(request) as client_left:
            result = await run_session_turn(
                session,
                stored,
                text,
                model=model,
                settings=settings,
                context=context,
                # The trace's ID is the request's, the one in X-Request-ID and the request log.
                tracer=None if tracing is None else tracing.tracer(),
                run_id=uuid.UUID(request.state.request_id),
                now=now,
                client_left=client_left,
            )
    except ApiError as error:
        await record_billed(record_usage, trace, error.code)
        _log_turn(log, trace)
        error.usage = sum_usage(trace, model.id)
        raise
    except ClientLeft:
        await record_billed(record_usage, trace, None)
        _log_turn(log, trace)
        log["cancelled"] = True
        raise
    await record_billed(record_usage, trace, None)
    _log_turn(log, trace)
    turn = result.turn
    log["reply_length"] = len(turn.reply)
    log["asked_question"] = turn.question is not None
    log["item_count"] = len(turn.item_ids)
    log["source_count"] = len(turn.sources)
    # Counts alone: what the grounding dropped is the model's output, whatever it wrote.
    log["dropped_item_count"] = len(result.dropped_item_ids)
    log["dropped_chunk_count"] = len(result.dropped_chunk_ids)
    log["dropped_question"] = result.dropped_question
    usage = sum_usage(trace, model.id)
    await append_turn(session, stored, text, turn, usage, now)
    await session.commit()
    return turn, usage


def _log_turn(log: dict[str, object], trace: Trace) -> None:
    log["model_call_count"] = trace.model_calls
    log["tool_call_count"] = len(trace.calls)


@router.post(
    "/api/before-you-buy/sessions",
    status_code=201,
    response_class=AsciiJSONResponse,
    responses=error_responses(
        "invalid_request",
        "unauthorized",
        "forbidden",
        "rate_limited",
        "unsupported_image",
        "image_too_large",
        *TURN_ERRORS,
    ),
    dependencies=[Depends(require_client_header), Depends(within_request_limit)],
)
async def start_before_you_buy_session(
    body: BeforeYouBuySessionStart,
    request: Request,
    account: CurrentAccount,
    session: SessionDep,
    open_session: SessionmakerDep,
    settings: SettingsDep,
    model: BeforeYouBuyModelDep,
    embeddings: EmbeddingsDep,
    store: KnowledgeStoreDep,
    http_client: HttpClientDep,
    tracing: TracingDep,
    record_usage: UsageRecorder,
) -> BeforeYouBuySessionResult:
    """Start a session on a thing that the person is thinking of buying, as the recognition
    found it or as the assistant described it, and run the opening turn: the agent names what
    they own like it and asks what the new thing would do that those don't. With a photo, the
    session keeps a thumbnail of it.

    First the thing is embedded, as the duplicate check embeds an unsaved item, and the session
    keeps the account's items nearest to it, up to ten, with no threshold, which every turn's
    prompt lists with their use, age, price and cost per use, beside the notes about the person.
    The agent may look up other items and the knowledge base, through tools that only read. The
    embedding and each model call that the provider billed count in `GET /api/usage`, in a
    failed request too. A failed opening turn leaves no session, and so does a client that
    leaves before the turn's last model call, which ends the turn there. A photo that is not a JPEG, PNG,
    WebP or GIF gets 415 `unsupported_image`, and one over the pixel limit 413
    `image_too_large`. Without an OpenRouter key, 503 `not_configured` before any work.
    """
    log: dict[str, object] = request.state.log_fields
    log["with_photo"] = body.photo is not None
    thing = BeforeYouBuyThing.model_validate(body.thing.model_dump())
    thumbnail = None if body.photo is None else await _thumbnail(body.photo)
    trace = Trace()
    try:
        similar_ids = await find_similar(session, account.id, thing, embeddings, trace)
    except ApiError as error:
        await record_billed(record_usage, trace, error.code)
        error.usage = sum_usage(trace, model.id)
        raise
    log["similar_count"] = len(similar_ids)
    stored = new_session(account.id, thing, thumbnail, similar_ids, datetime.now(UTC))
    context = ToolContext(
        open_session,
        account.id,
        embeddings,
        trace,
        store,
        WeatherClient(http_client),
        http_client,
        settings,
    )
    _turn_result, usage = await _turn(
        request,
        stored,
        OPENING,
        context,
        session=session,
        settings=settings,
        model=model,
        tracing=tracing,
        record_usage=record_usage,
    )
    return BeforeYouBuySessionResult(**dict(session_response(stored)), usage=usage)


@router.get(
    "/api/before-you-buy/sessions/{session_id}",
    response_class=AsciiJSONResponse,
    responses=error_responses("unauthorized", "forbidden", "not_found"),
    dependencies=[Depends(require_client_header)],
)
async def read_before_you_buy_session(
    session_id: SessionId, account: CurrentAccount, session: SessionDep
) -> BeforeYouBuySession:
    """The session with its turns, the opening turn first. A session that is not the account's
    gets 404."""
    return session_response(await _session(session, account.id, session_id))


@router.post(
    "/api/before-you-buy/sessions/{session_id}/messages",
    response_class=AsciiJSONResponse,
    responses=error_responses(
        "invalid_request", "unauthorized", "forbidden", "rate_limited", "not_found", *TURN_ERRORS
    ),
    dependencies=[Depends(require_client_header), Depends(within_request_limit)],
)
async def send_before_you_buy_message(
    session_id: SessionId,
    body: BeforeYouBuyMessageInput,
    request: Request,
    account: CurrentAccount,
    session: SessionDep,
    open_session: SessionmakerDep,
    settings: SettingsDep,
    model: BeforeYouBuyModelDep,
    embeddings: EmbeddingsDep,
    store: KnowledgeStoreDep,
    http_client: HttpClientDep,
    tracing: TracingDep,
    record_usage: UsageRecorder,
) -> BeforeYouBuyTurnResult:
    """Say something in the session and get the agent's turn on it: its reply, the items it
    names, the advice it draws on and its question. The agent reads the session's last ten
    turns, the thing, the items nearest to it as the catalog holds them now, and the notes about
    the person.

    A failed turn leaves the session as it was, and so does a client that leaves before the
    turn's last model call, which ends the turn there. Two turns sent at once are both stored,
    in the order they end. A closed session gets 400 `invalid_request`, and a session that is
    not the account's 404.
    """
    stored = await _session(session, account.id, session_id)
    if stored.status == "closed":
        problem = FieldError(
            field="path.session_id", code="session_closed", message="The session is closed"
        )
        raise invalid_request([problem])
    context = ToolContext(
        open_session,
        account.id,
        embeddings,
        Trace(),
        store,
        WeatherClient(http_client),
        http_client,
        settings,
    )
    turn, usage = await _turn(
        request,
        stored,
        body.text,
        context,
        session=session,
        settings=settings,
        model=model,
        tracing=tracing,
        record_usage=record_usage,
    )
    return BeforeYouBuyTurnResult(**dict(turn), usage=usage)


@router.post(
    "/api/before-you-buy/sessions/{session_id}/close",
    status_code=204,
    responses=error_responses("invalid_request", "unauthorized", "forbidden", "not_found"),
    dependencies=[Depends(require_client_header)],
)
async def close_before_you_buy_session(
    session_id: SessionId, body: BeforeYouBuyClose, account: CurrentAccount, session: SessionDep
) -> None:
    """Close the session with the person's decision: `skip`, they don't need the thing, or
    `buy`, they still want it. It takes no more messages, and stays readable. Closing it again
    changes nothing, the first decision included. A session that is not the account's gets 404.
    """
    stored = await _session(session, account.id, session_id)
    close_session(stored, body.outcome, datetime.now(UTC))
    await session.commit()
