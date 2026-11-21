"""The API's error codes, the error body and the exception that produces it."""

from typing import Any, Literal

from pydantic import Field

from app.privacy.schemas import PrivacyCategory
from app.schemas import ApiModel, Usage

ErrorCode = Literal[
    "invalid_request",
    "unauthorized",
    "forbidden",
    "invalid_signup_password",
    "signup_closed",
    "invalid_password",
    "not_found",
    "name_taken",
    "unsupported_image",
    "image_too_large",
    "unsupported_audio",
    "audio_too_large",
    "request_too_large",
    "not_an_archive",
    "missing_catalog",
    "invalid_catalog",
    "unsupported_catalog_version",
    "archive_too_large",
    "too_many_notes",
    "sensitive_content",
    "personal_data",
    "low_confidence",
    "unsupported_content",
    "invalid_model_output",
    "call_limit_exceeded",
    "rate_limited",
    "provider_error",
    "provider_timeout",
    "not_configured",
]

ERROR_STATUS: dict[ErrorCode, int] = {
    "invalid_request": 400,
    "unauthorized": 401,
    "forbidden": 403,
    "invalid_signup_password": 403,
    "signup_closed": 403,
    "invalid_password": 403,
    "not_found": 404,
    "name_taken": 409,
    "unsupported_image": 415,
    "image_too_large": 413,
    "unsupported_audio": 415,
    "audio_too_large": 413,
    "request_too_large": 413,
    "not_an_archive": 400,
    "missing_catalog": 400,
    "invalid_catalog": 400,
    "unsupported_catalog_version": 400,
    "archive_too_large": 413,
    "too_many_notes": 400,
    "sensitive_content": 422,
    "personal_data": 422,
    "low_confidence": 422,
    "unsupported_content": 422,
    "invalid_model_output": 502,
    "call_limit_exceeded": 502,
    "rate_limited": 429,
    "provider_error": 502,
    "provider_timeout": 504,
    "not_configured": 503,
}


class FieldError(ApiModel):
    """One problem of a failed validation."""

    field: str = Field(
        description="Where in the request, such as `body.name`, `body.tags.3` or `path.item_id`, "
        "or in an archive's `catalog.json`, such as `items.3.name`"
    )
    code: str = Field(
        description="The rule that failed, one code per rule: Pydantic's error type, such as "
        "`missing`, `too_long` or `literal_error`, or the app's own, such as `nul_character`"
    )
    message: str = Field(description="For developers")


class ErrorDetail(ApiModel):
    code: ErrorCode
    message: str = Field(
        description="For developers. The frontend picks the user-facing text by code."
    )
    details: list[FieldError] | None = Field(
        default=None,
        description="The problems of a failed validation, with `invalid_request`, or of an "
        "archive's catalog, with `invalid_catalog`. Null otherwise.",
    )
    categories: list[PrivacyCategory] | None = Field(
        default=None,
        description="The kinds of personal data that the privacy check found on the photo, with "
        "`personal_data`. Null otherwise.",
    )


class ErrorResponse(ApiModel):
    error: ErrorDetail
    usage: Usage | None = Field(description="Null unless the provider billed the request")


class ApiError(Exception):
    """A failed request. `usage` is set when the provider billed the request, `details` for a
    failed validation, `categories` for a photo that shows personal data, and
    `retry_after_seconds`, the Retry-After header, for a request over the limit."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        usage: Usage | None = None,
        details: list[FieldError] | None = None,
        categories: list[PrivacyCategory] | None = None,
        retry_after_seconds: int | None = None,
    ) -> None:
        super().__init__(message)
        self.code: ErrorCode = code
        self.message = message
        self.usage = usage
        self.details = details
        self.categories = categories
        self.retry_after_seconds = retry_after_seconds


def invalid_request(problems: list[FieldError]) -> ApiError:
    """The error of a validation that a route does itself: 400 `invalid_request`, with the
    problems as its details and a message that lists them."""
    message = "; ".join(f"{problem.field}: {problem.message}" for problem in problems)
    return ApiError("invalid_request", message, details=problems)


def error_responses(*codes: ErrorCode) -> dict[int | str, dict[str, Any]]:
    """The OpenAPI `responses` of a route that returns `codes`: each status with its codes."""
    codes_by_status: dict[int, list[str]] = {}
    for code in codes:
        codes_by_status.setdefault(ERROR_STATUS[code], []).append(code)
    return {
        status: {"model": ErrorResponse, "description": ", ".join(names)}
        for status, names in sorted(codes_by_status.items())
    }
