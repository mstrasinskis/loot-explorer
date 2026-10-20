"""The response model of GET /api/usage."""

from pydantic import Field

from app.schemas import ApiModel


class UsageTotals(ApiModel):
    request_count: int = Field(description="The requests that the provider billed")
    total_tokens: int
    total_cents: float = Field(description="US cents, rounded to six decimals")


class UsageResponse(UsageTotals):
    first_request_at: int | None = Field(
        description="Unix milliseconds, or null while there are no requests"
    )
    last_request_at: int | None = Field(
        description="Unix milliseconds, or null while there are no requests"
    )
    transcription: UsageTotals = Field(
        description="The part of the totals that the transcriptions of recorded messages billed"
    )
    privacy: UsageTotals = Field(
        description="The part of the totals that the privacy checks of photos billed"
    )
