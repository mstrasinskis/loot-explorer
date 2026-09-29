"""The API models of the account routes."""

from pydantic import Field

from app.schemas import ApiModel, StrictApiModel

# The bounds of SIGNUP_PASSWORD. Nothing limits the guesses, so the password must be long, and it
# must fit in the request body below.
MIN_SIGNUP_PASSWORD_LENGTH = 16
MAX_SIGNUP_PASSWORD_LENGTH = 128


class CreateAccountRequest(StrictApiModel):
    signup_password: str | None = Field(
        default=None,
        max_length=MAX_SIGNUP_PASSWORD_LENGTH,
        description="The server's sign-up password, if it has one. A server without one ignores "
        "it.",
    )


class CreateAccountResponse(ApiModel):
    token: str = Field(
        description="The account's only credential. No other response holds it, and a lost "
        "token cannot be recovered."
    )
    created_at: int = Field(description="Unix milliseconds")


class AccountResponse(ApiModel):
    created_at: int = Field(description="Unix milliseconds")
    item_count: int
