"""The API models of the account routes."""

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
        description="The account's only credential. No other response holds it, and a lost "
        "token cannot be recovered."
    )
    created_at: int = Field(description="Unix milliseconds")


class AccountResponse(ApiModel):
    created_at: int = Field(description="Unix milliseconds")
    item_count: int
    mcp_enabled: bool = Field(
        description="Whether the MCP server serves the account's catalog. Off for a new account."
    )


class UpdateAccountRequest(StrictApiModel):
    mcp_enabled: bool = Field(
        description="Whether the MCP server serves the account's catalog to the AI assistants "
        "that send its token."
    )
