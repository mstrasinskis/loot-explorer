"""The API models of the account routes."""

from typing import Literal

from pydantic import Field

from app.config import MAX_SIGNUP_PASSWORD_LENGTH
from app.schemas import ApiModel, StrictApiModel


class CreateAccountRequest(StrictApiModel):
    signup_password: str | None = Field(
        default=None,
        max_length=MAX_SIGNUP_PASSWORD_LENGTH,
        description="The server's sign-up password, if it has one. A server without one ignores "
        "it.",
    )


class CreateAccountResponse(ApiModel):
    token: str = Field(
        description="The account's credential, beside the passkeys that Settings adds. Only "
        "the token's replacement answers with another, and a lost token cannot be recovered."
    )
    created_at: int = Field(description="Unix milliseconds")


class AccountResponse(ApiModel):
    created_at: int = Field(description="Unix milliseconds")
    item_count: int
    signed_in_by: Literal["token", "passkey"] = Field(
        description="What the request's Bearer secret is: the account's token, or a sign-in "
        "that a passkey opened, which expires."
    )


class TokenResponse(ApiModel):
    token: str = Field(
        description="The account's new token, which only this response holds. The old one "
        "stopped working, and the passkeys and the sign-ins stay."
    )
