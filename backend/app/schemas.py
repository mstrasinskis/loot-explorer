"""API models that more than one router uses."""

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class ApiModel(BaseModel):
    """A model with camelCase JSON keys, as the frontend already uses."""

    model_config = ConfigDict(
        alias_generator=to_camel, validate_by_name=True, serialize_by_alias=True
    )


class Usage(ApiModel):
    """What the provider billed for the request."""

    model: str = Field(description="The configured recognition model")
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_cents: float = Field(description="US cents, rounded to six decimals")
