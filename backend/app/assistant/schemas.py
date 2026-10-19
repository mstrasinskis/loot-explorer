"""The API models of the assistant chat."""

import uuid
from typing import Annotated, Any, Literal

from pydantic import Field, Strict, StringConstraints, field_validator
from pydantic_core import PydanticCustomError

from app.before_you_buy.thing import BeforeYouBuyThing
from app.catalog.fields import Storable
from app.errors import ErrorDetail
from app.schemas import ApiModel, IsoDate, StrictApiModel, Usage

MAX_MESSAGE_LENGTH = 4_000


class Location(StrictApiModel):
    """The person's approximate location, as the browser gives it with the person's permission,
    rounded to two decimals there, about a kilometre. The weather tool passes it to Open-Meteo
    when the question names no place, and nothing stores or logs it
    (docs/adr/0018-open-meteo-weather.md)."""

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class AssistantRequest(StrictApiModel):
    # A UUID comes as a string, which the strict model would refuse
    id: Annotated[uuid.UUID, Strict(False)] = Field(
        description="The message's ID, which the client makes, a new UUID for each message. A "
        "request sent again with the ID of a message whose answer is stored, after a lost "
        "answer, gets that answer and starts no run."
    )
    text: Annotated[str, StringConstraints(max_length=MAX_MESSAGE_LENGTH), Storable] = Field(
        description="The person's message. The server puts the conversation's last ten "
        "exchanges before it."
    )
    today: IsoDate | None = Field(
        default=None,
        description="The date of today where the person is, YYYY-MM-DD, from which the assistant "
        'resolves "tomorrow" or "Saturday". Without it, the assistant has no date.',
    )
    location: Location | None = Field(
        default=None,
        description="The person's approximate location, for the weather of what to wear when the "
        "question names no place: rounded to two decimals, sent once the person has shared it, "
        "and never stored or logged.",
    )

    @field_validator("text")
    @classmethod
    def _check_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise PydanticCustomError("blank", "A message must not be blank")
        return value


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
    needs_location: bool = Field(
        description="True when the weather tool failed for want of a location: the question "
        "named no place, and the request held none. The reply says so, and the app offers to "
        "share the location."
    )
    offers_decluttering: bool = Field(
        description="True when the person asked to declutter a part of their catalog, or one "
        "item, and `items` holds it: the app then offers to look at the items for what could go, "
        "a start of a decluttering session, `POST /api/decluttering/sessions` with their IDs."
    )
    purchase: BeforeYouBuyThing | None = Field(
        description="The thing, when the person is thinking of buying something, as the "
        "conversation describes it: the app then offers to think the purchase over with them, a "
        "Before you buy session on it, `POST /api/before-you-buy/sessions` with the thing and no "
        "photo. Null otherwise."
    )
    open_item_id: uuid.UUID | None = Field(
        description="The ID of the item to open on the screen, one of `items`, when the person "
        "asked to see, open, change or delete it: the app opens the item's card, where the edit "
        "and the delete are. Null otherwise."
    )


class AssistantMessage(ApiModel):
    """One exchange of the conversation, as the server keeps it."""

    id: uuid.UUID = Field(description="The message's ID, as the client made it")
    text: str = Field(description="The person's message")
    answer: AssistantResponse = Field(description="The answer, as the run returned it")


class AssistantConversation(ApiModel):
    """The conversation so far: the last ten exchanges, oldest first."""

    messages: list[AssistantMessage]


class AssistantStepEvent(ApiModel):
    """A tool call that has ended, sent while the run goes on."""

    type: Literal["step"]
    tool_call: ToolCall


class AssistantAnswerEvent(ApiModel):
    """The last event of a run that answered."""

    type: Literal["answer"]
    answer: AssistantResponse


class AssistantErrorEvent(ApiModel):
    """The last event of a run that failed, with the API's error body."""

    type: Literal["error"]
    error: ErrorDetail
    usage: Usage | None = Field(description="Null unless the provider billed the run")


AssistantEvent = Annotated[
    AssistantStepEvent | AssistantAnswerEvent | AssistantErrorEvent, Field(discriminator="type")
]
