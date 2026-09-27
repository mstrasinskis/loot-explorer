"""The API models of the assistant chat."""

import uuid
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints, field_validator
from pydantic_core import PydanticCustomError

from app.catalog.schemas import Storable
from app.schemas import ApiModel, StrictApiModel, Usage

MAX_MESSAGES = 20
MAX_MESSAGE_LENGTH = 4_000


class ChatMessage(StrictApiModel):
    role: Literal["user", "assistant"]
    content: Annotated[str, StringConstraints(max_length=MAX_MESSAGE_LENGTH), Storable]

    @field_validator("content")
    @classmethod
    def _check_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise PydanticCustomError("blank", "A message must not be blank")
        return value


class AssistantRequest(StrictApiModel):
    messages: list[ChatMessage] = Field(
        min_length=1,
        max_length=MAX_MESSAGES,
        description="The conversation so far, oldest first, with the user's new message last. "
        "The server keeps nothing between requests.",
    )

    @field_validator("messages")
    @classmethod
    def _check_last_is_the_users(cls, messages: list[ChatMessage]) -> list[ChatMessage]:
        if messages[-1].role != "user":
            raise PydanticCustomError(
                "last_message_not_user", "The last message must be the user's"
            )
        return messages


class CitedItem(ApiModel):
    id: uuid.UUID
    name: str


class Source(ApiModel):
    """A knowledge-base chunk that the reply draws on."""

    chunk_id: uuid.UUID
    document_path: str = Field(description="The document's path in the library")
    title: str = Field(description="The document's title")
    section_path: str = Field(description="The chunk's section in the document")


class ToolCall(ApiModel):
    """One call of a tool during the run."""

    name: str
    arguments: dict[str, Any] = Field(description="What the model passed, as it passed it")
    status: Literal["ok", "error"]
    duration_ms: int
    summary: str = Field(description="Such as `3 items`, or `failed`")


class AssistantResponse(ApiModel):
    reply: str = Field(description="The answer, in plain text")
    question: str | None = Field(
        description="A clarifying question, when the request was ambiguous. Null otherwise."
    )
    items: list[CitedItem] = Field(
        description="The items that the reply names: only ones a tool returned in this request"
    )
    sources: list[Source] = Field(description="The chunks that the advice comes from")
    tool_calls: list[ToolCall] = Field(description="In call order")
    usage: Usage | None = Field(
        description="The sum over the run's model calls and its tools' embeddings, under the chat "
        "model's name. Null when the provider billed nothing."
    )
