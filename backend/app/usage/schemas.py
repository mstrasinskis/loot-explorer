"""The response model of GET /api/usage."""

from pydantic import Field

from app.schemas import ApiModel


class UsageResponse(ApiModel):
    request_count: int = Field(description="The requests that the provider billed")
    total_tokens: int
    total_cents: float = Field(description="US cents, rounded to six decimals")
    first_request_at: int | None = Field(
        description="Unix milliseconds, or null while there are no requests"
    )
    last_request_at: int | None = Field(
        description="Unix milliseconds, or null while there are no requests"
    )
