import json
import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Literal

import httpx
from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import Settings, get_settings
from app.db import create_engine
from app.errors import ERROR_STATUS, ApiError, ErrorCode, ErrorDetail, ErrorResponse
from app.recognition.router import router as recognition_router
from app.responses import AsciiJSONResponse
from app.schemas import Usage

REQUEST_ID_HEADER = "X-Request-ID"

logger = logging.getLogger(__name__)
router = APIRouter()


class HealthResponse(BaseModel):
    status: Literal["ok"]


@router.get("/api/health")
def health() -> HealthResponse:
    return HealthResponse(status="ok")


def error_response(
    request: Request, code: ErrorCode, message: str, usage: Usage | None = None
) -> Response:
    request.state.log_fields["error_code"] = code
    body = ErrorResponse(error=ErrorDetail(code=code, message=message), usage=usage)
    return AsciiJSONResponse(body.model_dump(mode="json"), status_code=ERROR_STATUS[code])


async def handle_api_error(request: Request, exc: Exception) -> Response:
    assert isinstance(exc, ApiError)
    return error_response(request, exc.code, exc.message, exc.usage)


async def handle_validation_error(request: Request, exc: Exception) -> Response:
    assert isinstance(exc, RequestValidationError)
    # Only where and what, never the input, which can be image bytes.
    problems = "; ".join(
        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}" for error in exc.errors()
    )
    return error_response(request, "invalid_request", problems)


async def handle_http_exception(request: Request, exc: Exception) -> Response:
    assert isinstance(exc, StarletteHTTPException)
    # FastAPI raises a 400 when it cannot parse the body, such as malformed multipart.
    # Routing errors, such as 404 and 405, keep the default body.
    if exc.status_code == 400:
        return error_response(request, "invalid_request", str(exc.detail))
    return await http_exception_handler(request, exc)


async def log_request(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Give each request an ID and log one line for it, with what the route added."""
    request_id = uuid.uuid4().hex
    request.state.log_fields = {}
    started = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers[REQUEST_ID_HEADER] = request_id
        return response
    finally:
        fields = {
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status": status,
            "latency_ms": round((time.perf_counter() - started) * 1000),
            **request.state.log_fields,
        }
        logger.info("request %s", json.dumps(fields))


def _configure_logging() -> None:
    app_logger = logging.getLogger("app")
    if not app_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s %(message)s"))
        app_logger.addHandler(handler)
        app_logger.setLevel(logging.INFO)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. uvicorn calls this with `--factory`.

    A factory rather than a module-level app keeps imports free of side
    effects, so tests never read `backend/.env`.
    """
    if settings is None:
        settings = get_settings()
    _configure_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Fails without POSTGRES_PASSWORD. The engine connects only when a query needs it.
        engine = create_engine(settings)
        # Async sessions cannot lazy-load, so queries load what they need explicitly, and
        # loaded objects stay readable after a commit.
        app.state.sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
        try:
            # One client for the app's lifetime, so connections to OpenRouter are reused.
            async with httpx.AsyncClient(timeout=settings.openrouter_timeout_seconds) as client:
                app.state.http_client = client
                yield
        finally:
            await engine.dispose()

    app = FastAPI(
        title="Saccus API",
        version="0.1.0",
        # Operation IDs are the route function names, such as "health".
        generate_unique_id_function=lambda route: route.name,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.add_exception_handler(ApiError, handle_api_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_exception)
    app.middleware("http")(log_request)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["X-Requested-With"],
        expose_headers=[REQUEST_ID_HEADER],
    )
    app.include_router(router)
    app.include_router(recognition_router)
    return app
