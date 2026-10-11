"""The base of the API models, and what more than one router shares."""

import re
from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field
from pydantic.alias_generators import to_camel
from pydantic_core import PydanticCustomError

_UNIX_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def unix_ms(moment: datetime) -> int:
    """Times in the API are Unix milliseconds, as in the frontend."""
    return (moment - _UNIX_EPOCH) // timedelta(milliseconds=1)


def _parse_iso_date(value: object) -> object:
    """A date as `YYYY-MM-DD`, the form the frontend sends, and nothing else."""
    if isinstance(value, str):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise PydanticCustomError("invalid_date", "A date in the form YYYY-MM-DD")
        try:
            return date.fromisoformat(value)
        except ValueError:
            raise PydanticCustomError("invalid_date", "A date in the form YYYY-MM-DD") from None
    return value


IsoDate = Annotated[date, BeforeValidator(_parse_iso_date)]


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
