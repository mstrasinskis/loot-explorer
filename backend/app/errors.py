"""The API's error codes, the error body and the exception that produces it."""

from typing import Any, Literal

from pydantic import Field

from app.schemas import ApiModel, Usage

ErrorCode = Literal[
    "invalid_request",
    "unauthorized",
    "forbidden",
    "not_found",
    "unsupported_image",
    "image_too_large",
    "sensitive_content",
    "low_confidence",
    "unsupported_content",
    "invalid_model_output",
    "provider_error",
    "provider_timeout",
    "not_configured",
]

ERROR_STATUS: dict[ErrorCode, int] = {
    "invalid_request": 400,
    "unauthorized": 401,
    "forbidden": 403,
    "not_found": 404,
    "unsupported_image": 415,
    "image_too_large": 413,
    "sensitive_content": 422,
    "low_confidence": 422,
    "unsupported_content": 422,
    "invalid_model_output": 502,
    "provider_error": 502,
    "provider_timeout": 504,
    "not_configured": 503,
}


class ErrorDetail(ApiModel):
    code: ErrorCode
    message: str = Field(
        description="For developers. The frontend picks the user-facing text by code."
    )


class ErrorResponse(ApiModel):
    error: ErrorDetail
    usage: Usage | None = Field(description="Null unless the provider billed the request")


class ApiError(Exception):
    """A failed request. `usage` is set when the provider billed the request."""

    def __init__(self, code: ErrorCode, message: str, usage: Usage | None = None) -> None:
        super().__init__(message)
        self.code: ErrorCode = code
        self.message = message
        self.usage = usage


def error_responses(*codes: ErrorCode) -> dict[int | str, dict[str, Any]]:
    """The OpenAPI `responses` of a route that returns `codes`: each status with its codes."""
    codes_by_status: dict[int, list[str]] = {}
    for code in codes:
        codes_by_status.setdefault(ERROR_STATUS[code], []).append(code)
    return {
        status: {"model": ErrorResponse, "description": ", ".join(names)}
        for status, names in sorted(codes_by_status.items())
    }
