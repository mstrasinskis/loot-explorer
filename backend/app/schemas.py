"""API models that more than one router uses."""

from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

_UNIX_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def unix_ms(moment: datetime) -> int:
    """Times in the API are Unix milliseconds, as in the frontend."""
    return (moment - _UNIX_EPOCH) // timedelta(milliseconds=1)


class ApiModel(BaseModel):
    """A model with camelCase JSON keys, as the frontend already uses."""

    model_config = ConfigDict(
        alias_generator=to_camel, validate_by_name=True, serialize_by_alias=True
    )


class Usage(ApiModel):
    """What the provider billed for the request."""

    model: str = Field(description="The configured model that served the request")
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_cents: float = Field(description="US cents, rounded to six decimals")


class StrictApiModel(ApiModel):
    """A model that requests send: `true` and `"5"` are not numbers, and neither NaN nor
    infinity is allowed. Unknown fields are errors.

    Strictness does not reach nested models, so they need this base too.
    """

    model_config = ConfigDict(strict=True, allow_inf_nan=False, extra="forbid")


class DimensionsCm(StrictApiModel):
    """An item's width, height and depth in centimeters."""

    width: float = Field(ge=0)
    height: float = Field(ge=0)
    depth: float = Field(ge=0)
