import asyncio
import ipaddress
import json
import logging
import re
import time
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from pydantic import Field
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.archive.router import IMPORT_PATH
from app.archive.router import router as archive_router
from app.assistant.agent import build_assistant_model
from app.assistant.router import RunningMessages
from app.assistant.router import router as assistant_router
from app.auth.router import router as auth_router
from app.auth.tokens import REDACT_TOKENS
from app.background_blur.router import router as background_blur_router
from app.background_blur.service import WORKER, BackgroundBlur, BackgroundBlurDep
from app.before_you_buy.agent import build_before_you_buy_model
from app.before_you_buy.router import router as before_you_buy_router
from app.catalog.photo_sweep import sweep_photos
from app.catalog.photos import PhotoStore
from app.catalog.router import router as catalog_router
from app.config import Settings, app_version, get_settings
from app.db import create_engine
from app.dependencies import SettingsDep
from app.disconnect import CLIENT_LEFT_STATUS, ClientLeft
from app.errors import ERROR_STATUS, ApiError, ErrorCode, ErrorDetail, ErrorResponse, FieldError
from app.frontend import is_api_path, serve_frontend
from app.functions.router import router as functions_router
from app.knowledge.store import KnowledgeStore
from app.llm.chat import chat_model_ids
from app.llm.embeddings import OpenRouterEmbeddings
from app.llm.tracing import build_tracing
from app.log_format import LogFormat, LogLevel, set_format
from app.profile.router import router as profile_router
from app.recognition.router import router as recognition_router
from app.request_limit import RequestLimit
from app.responses import AsciiJSONResponse
from app.schemas import ApiModel, Usage, unix_ms
from app.search.router import router as search_router
from app.transcription.router import router as transcription_router
from app.usage.router import router as usage_router

REQUEST_ID_HEADER = "X-Request-ID"
HEALTH_PATH = "/api/health"
# What a body may hold beside the largest upload: the multipart framing and the other fields
BODY_SLACK_BYTES = 64 * 1024
# A Host header: a name or a bracketed IPv6 address, and a port
_HOST_HEADER = re.compile(r"(?P<name>\[[0-9A-Fa-f:.]+\]|[^\[\]:/@\s]+)(?::[0-9]+)?")
# The API's JSON holds the catalog, the notes and the conversation, which no cache should keep.
NO_STORE = "no-store"

logger = logging.getLogger(__name__)
router = APIRouter()


class BackgroundBlurStop(ApiModel):
    stopped_at: int = Field(
        description="When the server learned of the stop, in Unix milliseconds: at once, or at "
        "its next start when the whole server stopped"
    )
    model: str = Field(description="The BACKGROUND_BLUR_MODEL that the worker ran")
    exit_status: int | None = Field(
        description="The worker's exit status, negative for the signal that stopped it: -9 is "
        "SIGKILL, which Linux sends when the memory runs out. Null when the whole server "
        "stopped while the worker ran, as a host stops an instance beyond its memory"
    )


class HealthResponse(ApiModel):
    status: Literal["ok"]
    version: str = Field(description="The app's version, MAJOR.MINOR.PATCH")
    source_url: str = Field(description="Where the source of this version is, SOURCE_URL")
    background_blur: bool = Field(
        description="Whether the instance blurs the background of a photo: false when its "
        "BACKGROUND_BLUR_MODEL is off"
    )
    background_blur_stops: int = Field(
        description="How many times the background blur's worker stopped unexpectedly on this "
        "data directory, which says that the instance may have too little memory for its model"
    )
    last_background_blur_stop: BackgroundBlurStop | None = Field(
        description="The last of those stops, or null"
    )


@router.get(HEALTH_PATH)
def health(settings: SettingsDep, background_blur: BackgroundBlurDep) -> HealthResponse:
    """The server's status, with the version, the source, whether it blurs a photo's
    background and the stops of the blur's worker, which need no sign-in
    (docs/adr/0035-releases-and-versions.md, docs/adr/0044-background-blur-by-a-model-in-the-
    image.md)."""
    stop = background_blur.last_stop
    return HealthResponse(
        status="ok",
        version=app_version(),
        source_url=settings.source_url,
        background_blur=settings.background_blur_model != "off",
        background_blur_stops=background_blur.stop_count,
        last_background_blur_stop=None
        if stop is None
        else BackgroundBlurStop(
            stopped_at=unix_ms(stop.stopped_at), model=stop.model, exit_status=stop.exit_status
        ),
    )


def error_response(
    request: Request,
    code: ErrorCode,
    message: str,
    usage: Usage | None = None,
    details: list[FieldError] | None = None,
    retry_after_seconds: int | None = None,
) -> Response:
    request.state.log_fields["error_code"] = code
    body = ErrorResponse(
        error=ErrorDetail(code=code, message=message, details=details),
        usage=usage,
    )
    status = ERROR_STATUS[code]
    headers: dict[str, str] = {}
    # A 401 must name the scheme that authenticates (RFC 9110).
    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    if retry_after_seconds is not None:
        headers["Retry-After"] = str(retry_after_seconds)
    return AsciiJSONResponse(body.model_dump(mode="json"), status_code=status, headers=headers)


async def handle_api_error(request: Request, exc: Exception) -> Response:
    assert isinstance(exc, ApiError)
    return error_response(
        request,
        exc.code,
        exc.message,
        exc.usage,
        exc.details,
        exc.retry_after_seconds,
    )


async def handle_client_left(request: Request, exc: Exception) -> Response:
    """The answer to a request whose client left before it, which no client reads, so that
    the log line tells it from a failure."""
    return Response(status_code=CLIENT_LEFT_STATUS)


async def handle_validation_error(request: Request, exc: Exception) -> Response:
    assert isinstance(exc, RequestValidationError)
    # Only where and what, never the input, which can be image bytes. The code is the rule
    # that failed: Pydantic's error type, or the type of the PydanticCustomError of our own rule.
    details = [
        FieldError(
            field=".".join(str(part) for part in error["loc"]),
            code=error["type"],
            message=error["msg"],
        )
        for error in exc.errors()
    ]
    message = "; ".join(f"{detail.field}: {detail.message}" for detail in details)
    return error_response(request, "invalid_request", message, details=details)


async def handle_http_exception(request: Request, exc: Exception) -> Response:
    assert isinstance(exc, StarletteHTTPException)
    # FastAPI raises a 400 when it cannot parse the body, such as malformed multipart.
    # Routing errors, such as 404 and 405, keep the default body.
    if exc.status_code == 400:
        return error_response(request, "invalid_request", str(exc.detail))
    if isinstance(exc, BodyTooLarge):
        return error_response(request, "request_too_large", str(exc.detail))
    return await http_exception_handler(request, exc)


class BodyTooLarge(StarletteHTTPException):
    """A body that grew past the limit while a route read it. An HTTPException, because FastAPI
    turns any other error of its body reading into a 400."""

    def __init__(self, max_bytes: int) -> None:
        super().__init__(413, f"The request body is larger than {max_bytes} bytes.")


class BodyLimit:
    """Refuses a request body larger than `max_bytes`, or than the limit that `path_limits` gives
    its path: at once by its Content-Length, and by the bytes received for a body sent without
    one. FastAPI reads and parses the whole body before a route's dependencies run, the client
    header's and the sign-in's checks among them, so without this a caller with no sign-in could
    make the server hold a body of any size in memory, or spool a multipart one to disk. A route
    with a larger limit reads its body itself, after those checks."""

    def __init__(
        self, app: ASGIApp, max_bytes: int, path_limits: dict[str, int] | None = None
    ) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.path_limits = path_limits or {}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        max_bytes = self.path_limits.get(scope["path"], self.max_bytes)
        declared = Headers(scope=scope).get("content-length", "")
        if declared.isdigit() and int(declared) > max_bytes:
            response = error_response(
                Request(scope), "request_too_large", BodyTooLarge(max_bytes).detail
            )
            await response(scope, receive, send)
            return
        received = 0

        async def receive_within_limit() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > max_bytes:
                    raise BodyTooLarge(max_bytes)
            return message

        await self.app(scope, receive_within_limit, send)


class HostCheck:
    """Refuses, with 400 `invalid_request`, a request to the API whose Host header names neither
    the host of BASE_URL nor the machine itself: `localhost`, a name under `.localhost`, or an IP
    address. A page that rebinds its DNS to the instance's address sends its own name in the
    Host, so it reaches nothing of the API, which would take it for its own origin and answer it
    with the cookie (docs/security-review.md, O-8). No such page can send a loopback name or an IP
    address, which only a page of that address, or a client that is no page, sends.

    The health check answers any Host, since a host's checks send names of their own, and so do
    the build's files, which hold nothing of an account."""

    def __init__(self, app: ASGIApp, base_host: str) -> None:
        self.app = app
        self.base_host = base_host

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or not is_api_path(scope["path"])
            or scope["path"] == HEALTH_PATH
            or is_trusted_host(Headers(scope=scope).get("host", ""), self.base_host)
        ):
            await self.app(scope, receive, send)
            return
        response = error_response(
            Request(scope), "invalid_request", "The Host header names no address of this instance."
        )
        await response(scope, receive, send)


def is_trusted_host(header: str, base_host: str) -> bool:
    """Whether a Host header names `base_host`, the host of BASE_URL, or the machine itself."""
    match = _HOST_HEADER.fullmatch(header)
    if match is None:
        return False
    name = match["name"].lower()
    if name in (base_host, "localhost") or name.endswith(".localhost"):
        return True
    try:
        ipaddress.ip_address(name.removeprefix("[").removesuffix("]"))
    except ValueError:
        return False
    return True


class NoStore:
    """Adds `Cache-Control: no-store` to each response of the API that names no caching of its
    own, so that neither the browser's cache nor a proxy keeps the JSON of a catalog. The
    pictures, which the browser keeps by their versions, and the export name their own."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not is_api_path(scope["path"]):
            await self.app(scope, receive, send)
            return

        async def send_with_cache_control(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message).setdefault("Cache-Control", NO_STORE)
            await send(message)

        await self.app(scope, receive, send_with_cache_control)


class RequestLog:
    """Gives each request an ID, in `request.state.request_id` and the X-Request-ID header, and
    logs one line for it, with what the route added to `request.state.log_fields`, once the
    response has ended. A plain ASGI middleware, because Starlette's `BaseHTTPMiddleware` returns
    when a response starts, before a stream has ended.

    A health check that answered 200 gets no line: Docker asks every 30 seconds, a host's checks
    may ask more often, and those lines would bury the people's requests. One that failed keeps
    its line."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid.uuid4().hex
        log_fields: dict[str, object] = {}
        # What request.state reads
        state = scope.setdefault("state", {})
        state["request_id"] = request_id
        state["log_fields"] = log_fields
        started = time.perf_counter()
        status = 500

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            if scope["path"] != HEALTH_PATH or status != 200:
                fields = {
                    "request_id": request_id,
                    "method": scope["method"],
                    "path": scope["path"],
                    "status": status,
                    "latency_ms": round((time.perf_counter() - started) * 1000),
                    **log_fields,
                }
                logger.info("request %s", json.dumps(fields))


def _remove_default_validation_errors(schema: dict[str, Any]) -> None:
    """FastAPI documents a 422 for every route with parameters, but the app answers a failed
    validation with 400 `invalid_request`, which `error_responses()` documents."""
    for operations in schema["paths"].values():
        for operation in operations.values():
            if operation["responses"].get("422", {}).get("description") == "Validation Error":
                del operation["responses"]["422"]
    for name in ("HTTPValidationError", "ValidationError"):
        schema.get("components", {}).get("schemas", {}).pop(name, None)


def _document_errors_as_json(schema: dict[str, Any]) -> None:
    """FastAPI documents a route's error responses in the media type of its successful one, but
    an error is JSON, a streaming route's too."""
    for operations in schema["paths"].values():
        for operation in operations.values():
            for status, response in operation["responses"].items():
                content = response.get("content", {})
                if status.startswith(("4", "5")) and "text/event-stream" in content:
                    content["application/json"] = content.pop("text/event-stream")


def configure_logging(level: LogLevel = "info", log_format: LogFormat = "json") -> None:
    """The app's log at `level`, its lines' fields in `log_format`. Each call sets both again,
    since the start logs before it has read the settings."""
    app_logger = logging.getLogger("app")
    if not app_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s %(message)s"))
        app_logger.addHandler(handler)
    app_logger.setLevel(level.upper())
    for handler in app_logger.handlers:
        set_format(handler, log_format)
    # uvicorn sets up its loggers before it calls the factory.
    for name in ("app", "uvicorn", "uvicorn.error", "uvicorn.access"):
        for handler in logging.getLogger(name).handlers:
            handler.addFilter(REDACT_TOKENS)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. uvicorn calls this with `--factory`.

    A factory rather than a module-level app keeps imports free of side
    effects, so tests never read `backend/.env`.
    """
    if settings is None:
        settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        # The engine opens the database file only when a query needs it.
        engine = create_engine(settings)
        app.state.engine = engine
        # Async sessions cannot lazy-load, so queries load what they need explicitly, and
        # loaded objects stay readable after a commit.
        app.state.sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
        app.state.knowledge_store = KnowledgeStore(engine)
        # With LANGSMITH_API_KEY, the client that the assistant's traces go through. It sends
        # from a thread of its own, and never fails a request (ADR-0015).
        tracing = build_tracing(settings)
        app.state.tracing = tracing
        # Its worker starts with the first photo to blur, and exits after a minute without one.
        background_blur = BackgroundBlur(
            settings.background_blur_model,
            worker=(
                *WORKER,
                f"--log-level={settings.log_level}",
                f"--log-format={settings.log_format}",
            ),
        )
        app.state.background_blur = background_blur
        try:
            # One client for the app's lifetime, so connections to OpenRouter are reused.
            async with httpx.AsyncClient(timeout=settings.openrouter_timeout_seconds) as client:
                app.state.http_client = client
                app.state.photos = PhotoStore(settings.photo_dir)
                app.state.embeddings = OpenRouterEmbeddings(client, settings)
                try:
                    # The models of each use for the two modes, which a request picks by its
                    # account's mode (ADR-0038)
                    model_ids = chat_model_ids(settings)
                    # ty narrows `settings` in this closure, but not in a comprehension in it.
                    app.state.assistant_models = {
                        model: build_assistant_model(client, settings, model)  # ty: ignore[invalid-argument-type]
                        for model in model_ids
                    }
                    app.state.before_you_buy_models = {
                        model: build_before_you_buy_model(client, settings, model)  # ty: ignore[invalid-argument-type]
                        for model in model_ids
                    }
                except ApiError:
                    # No key. The assistant and the Before you buy sessions then answer
                    # not_configured, as recognition does.
                    app.state.assistant_models = None
                    app.state.before_you_buy_models = None
                # Once, before the first request, so that no request writes a photo meanwhile
                await sweep_photos(app.state.sessionmaker, settings.photo_dir)
                # The blur's workers are recorded in the database, which only an instance that
                # its migrations made has: the tests of the routes that store nothing have none.
                if settings.database_file.exists():
                    await background_blur.keep_record(app.state.sessionmaker)
                yield
        finally:
            await background_blur.close()
            await engine.dispose()
            if tracing is not None:
                # The traces still queued, for a few seconds at most
                await asyncio.to_thread(tracing.flush)

    # The pages of the API's docs load their scripts from a CDN, which the site's policy refuses,
    # and on the site's origin they could send requests with the sign-in's cookie. So the backend
    # shows them only while it serves no frontend, as in development.
    serves_frontend = settings.static_dir is not None
    app = FastAPI(
        title="Loot Explorer API",
        version=app_version(),
        # Operation IDs are the route function names, such as "health".
        generate_unique_id_function=lambda route: route.name,
        lifespan=lifespan,
        docs_url=None if serves_frontend else "/docs",
        redoc_url=None if serves_frontend else "/redoc",
        # FastAPI's own OpenTelemetry spans, metrics and logs, the exceptions' messages among
        # them, all off: LangSmith alone traces, and only the runs (ADR-0015).
        telemetry={
            "tracing": False,
            "metrics": False,
            "logs": False,
            "operation_spans": False,
            "auto_configure": False,
        },
    )
    app.state.settings = settings
    app.state.request_limit = RequestLimit(settings.model_requests_per_minute)
    app.state.running_messages = RunningMessages()
    generate_openapi = app.openapi

    def openapi() -> dict[str, Any]:
        schema = generate_openapi()
        _remove_default_validation_errors(schema)
        _document_errors_as_json(schema)
        return schema

    app.openapi = openapi
    app.add_exception_handler(ApiError, handle_api_error)
    app.add_exception_handler(ClientLeft, handle_client_left)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_exception)
    # Inside RequestLog, which logs their refusals, and outside the routes, which read the body:
    # the Host before the body. The last one added runs first.
    app.add_middleware(
        BodyLimit,
        max_bytes=settings.max_upload_bytes + BODY_SLACK_BYTES,
        path_limits={IMPORT_PATH: settings.max_import_bytes},
    )
    app.add_middleware(HostCheck, base_host=settings.passkey_rp_id)
    app.add_middleware(NoStore)
    # The API's JSON and the build's text files, which a phone on a slow network waits for. Its
    # default exclusions leave the pictures and the export's ZIP, which it would not shrink, and
    # the event streams as they are. BREACH needs another site to make the browser send requests
    # whose compressed answers hold a secret: the sign-in's secret is in no body, and every route
    # that answers JSON requires the client header, which no other site can send.
    app.add_middleware(GZipMiddleware)
    app.add_middleware(RequestLog)
    app.include_router(router)
    app.include_router(auth_router)
    app.include_router(assistant_router)
    app.include_router(catalog_router)
    app.include_router(background_blur_router)
    app.include_router(archive_router)
    app.include_router(profile_router)
    app.include_router(recognition_router)
    app.include_router(transcription_router)
    app.include_router(functions_router)
    app.include_router(search_router)
    app.include_router(usage_router)
    app.include_router(before_you_buy_router)
    if settings.static_dir is not None:
        # One origin: no CORS, and the site's policy on every response (ADR-0033)
        serve_frontend(
            app, settings.static_dir, strict_transport=urlsplit(settings.base_url).scheme == "https"
        )
    return app
