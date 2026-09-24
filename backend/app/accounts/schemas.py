"""The response models of the account routes."""

from pydantic import Field

from app.schemas import ApiModel


class CreateAccountResponse(ApiModel):
    token: str = Field(
        description="The account's only credential. No other response holds it, and a lost "
        "token cannot be recovered."
    )
    created_at: int = Field(description="Unix milliseconds")


class AccountResponse(ApiModel):
    created_at: int = Field(description="Unix milliseconds")
    item_count: int
