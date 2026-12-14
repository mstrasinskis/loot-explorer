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
        description="The person's message. The server puts the conversation's latest "
        "exchanges before it, and the summary of the older ones in the assistant's prompt."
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


class TemperatureRange(ApiModel):
    min: int
    max: int


class WeatherWindow(ApiModel):
    """The forecast of one window that the weather tool read, as the summary of
    app/assistant/weather.py gives it to the model, without what the line above the reply leaves
    out."""

    day: IsoDate
    part: str | None = Field(description="`morning`, `afternoon` or `evening`, or null for the day")
    hours: str = Field(description="The window's hours where the place is, such as `07:00-22:00`")
    temperature_c: TemperatureRange
    precipitation_hours: str | None = Field(
        description="The hours with precipitation, such as `09:00-12:00, 15:00-16:00`. Null when "
        "none falls."
    )
    wind_gust_max_kmh: int | None
    weather: str | None = Field(
        description="The window's most severe weather in words, such as `light rain showers`"
    )


class ReplaceableItem(ApiModel):
    """An item of a group of things that could replace each other."""

    id: uuid.UUID
    name: str
    only: str = Field(
        description="What only this item does for the person and the others of the group do "
        "not, in a few words, or empty"
    )
    can_go: bool = Field(
        description="True when another item of the group does this item's job, so that it could "
        "go. Never true of an item that the person marked as loved."
    )


class ReplaceableGroup(ApiModel):
    """Items that do one job in the person's life, of which at least one could go."""

    job: str = Field(description="The job that the items share, in a few words")
    items: list[ReplaceableItem] = Field(description="Two or more, the nearest pair first")


class Replaceable(ApiModel):
    """What the search for the things that could replace each other found
    (docs/adr/0036-decluttering-in-the-chat.md). The items' marks are not in it: the app reads
    them from the catalog, so that an earlier answer shows the marks of today."""

    groups: list[ReplaceableGroup] = Field(description="Twelve at most, the nearest first")
    more_groups: int = Field(description="The groups beyond those in `groups`")
    pairs_compared: int = Field(
        description="The pairs of items whose verdicts the groups rest on, those that this "
        "search compared and those compared before"
    )
    pairs_waiting: int = Field(
        description="The pairs that this search did not get to, which the next one compares"
    )


class AssistantResponse(ApiModel):
    reply: str = Field(description="The answer, in plain text")
    question: str | None = Field(
        description="A clarifying question, when the request was ambiguous. Null otherwise."
    )
    items: list[CitedItem] = Field(
        description="The items that the reply names: only ones that a tool returned in this "
        "request or that the conversation named before it"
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
    weather: list[WeatherWindow] = Field(
        default_factory=list,
        description="Each window of the forecast that the weather tool read in this request, "
        "which the app shows in a line above the reply, with the credit to Open-Meteo under it. "
        "Empty when the tool read none.",
    )
    replaceable: Replaceable | None = Field(
        default=None,
        description="What the search for the things that could replace each other found, when "
        "the run made one: the app shows the groups under the reply, each item with the buttons "
        "that mark it. Null otherwise.",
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
    """The conversation so far: the latest exchanges, oldest first."""

    messages: list[AssistantMessage]


class AssistantStepEvent(ApiModel):
    """A tool call that has ended, sent while the run goes on."""

    type: Literal["step"]
    tool_call: ToolCall


class AssistantProgressEvent(ApiModel):
    """The search for the things that could replace each other, while it compares pairs of items
    with a model: sent as the comparing starts and after each of its calls."""

    type: Literal["progress"]
    pairs_total: int = Field(description="The pairs that this search compares")
    pairs_compared: int = Field(description="Those compared so far")
    seconds_left: int = Field(description="About how long the comparing still takes: an estimate")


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
    AssistantStepEvent | AssistantProgressEvent | AssistantAnswerEvent | AssistantErrorEvent,
    Field(discriminator="type"),
]
