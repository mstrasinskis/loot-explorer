"""The API models of Wannabuy: the thing the person is thinking of buying, the session in which
the agent talks it over with them, with its turns, and the bodies of its routes."""

import base64
import binascii
import re
import uuid
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, StringConstraints
from pydantic_core import PydanticCustomError

from app.assistant.schemas import MAX_MESSAGE_LENGTH, Source
from app.catalog.fields import (
    MAX_COLORS,
    MAX_NAME_LENGTH,
    MAX_NOTES_PER_ITEM,
    Category,
    Color,
    NoteText,
    Storable,
)
from app.decluttering.schemas import MessageText
from app.schemas import ApiModel, StrictApiModel, Usage

Outcome = Literal["skip", "buy"]
# The photo's crop as the frontend sends it, already small: the server makes the thumbnail.
MAX_PHOTO_LENGTH = 2_000_000
_DATA_URL = re.compile(r"data:image/[a-z]+;base64,(?P<data>[A-Za-z0-9+/]*={0,2})")


def _check_name(value: str) -> str:
    if not value.strip():
        raise PydanticCustomError("blank", "A name must not be blank")
    return value


def _check_unique_colors(value: list[Color]) -> list[Color]:
    if len(set(value)) < len(value):
        raise PydanticCustomError("duplicate_color", "Each color may appear only once")
    return value


def decode_photo(value: str) -> bytes:
    """The bytes of a photo's data URL, whose type the bytes themselves tell."""
    match = _DATA_URL.fullmatch(value)
    try:
        if match is None:
            raise ValueError
        data = base64.b64decode(match["data"], validate=True)
    except (ValueError, binascii.Error):
        raise PydanticCustomError(
            "invalid_photo", "A photo is a base64 data URL, such as data:image/jpeg;base64,…"
        ) from None
    if not data:
        raise PydanticCustomError("invalid_photo", "The photo is empty")
    return data


def _check_photo(value: str) -> str:
    decode_photo(value)
    return value


ThingName = Annotated[
    str, StringConstraints(max_length=MAX_NAME_LENGTH), Storable, AfterValidator(_check_name)
]
PhotoDataUrl = Annotated[
    str, StringConstraints(max_length=MAX_PHOTO_LENGTH), AfterValidator(_check_photo)
]


class WannabuyThing(ApiModel):
    """The thing that the person is thinking of buying, as the recognition or the chat described
    it, with the fields of an item."""

    name: str
    notes: list[str] = Field(
        description="One sentence each: what it is, its details and its purposes"
    )
    category: Category
    colors: list[Color] = Field(description="The dominant color first, or none when unknown")
    purchase_price: float | None = Field(
        description="US dollars, from its tag or the screen, or estimated, or null when unknown"
    )


class WannabuyThingInput(StrictApiModel):
    """The thing as a client sends it: as the recognition found it, or as the chat's answer
    described it."""

    name: ThingName
    notes: list[NoteText] = Field(
        default_factory=list, max_length=MAX_NOTES_PER_ITEM, description="One sentence each"
    )
    category: Category
    colors: Annotated[
        list[Color],
        Field(
            default_factory=list,
            max_length=MAX_COLORS,
            description="The dominant color first, each once, or none when unknown",
        ),
        AfterValidator(_check_unique_colors),
    ]
    purchase_price: float | None = Field(
        default=None, ge=0, description="US dollars, or null when unknown"
    )


class WannabuyTurn(ApiModel):
    """A turn of the agent: its reply, the person's items that it names, the advice it draws
    on, and its question."""

    reply: str = Field(description="Plain text")
    item_ids: list[uuid.UUID] = Field(
        description="The person's items that the reply names, which the agent was shown"
    )
    sources: list[Source] = Field(description="The knowledge-base chunks that the reply draws on")
    question: str | None = Field(description="One question for the person, or null")


class WannabuyTurnResult(WannabuyTurn):
    """A turn with what its request billed."""

    usage: Usage | None = Field(
        description="The sum over the turn's model calls and its tools' embeddings, under the "
        "chat model's name. Null when the provider billed nothing."
    )


class WannabuyMessage(ApiModel):
    """One exchange of a session: what the person said, and the agent's turn on it."""

    text: str = Field(description="The person's message. The first one is the app's opening line.")
    turn: WannabuyTurn


class WannabuySession(ApiModel):
    """A session on a thing, with its turns, the opening turn first."""

    id: uuid.UUID
    status: Literal["open", "closed"]
    outcome: Outcome | None = Field(
        description="How the person closed the session: `skip`, they don't need the thing, or "
        "`buy`, they still want it. Null while it is open."
    )
    created_at: int = Field(description="Unix milliseconds")
    updated_at: int = Field(description="Unix milliseconds, of the last turn or the close")
    thing: WannabuyThing
    thumbnail: str | None = Field(
        description="The thing's crop of the photo, a `data:image/jpeg;base64,…` URL, or null "
        "for a thing without a photo"
    )
    messages: list[WannabuyMessage]


class WannabuySessionResult(WannabuySession):
    """The session that a start returns, with what the start billed."""

    usage: Usage | None = Field(
        description="The sum over the thing's embedding and the opening turn's model calls and "
        "embeddings, under the chat model's name. Null when the provider billed nothing."
    )


class WannabuySessionStart(StrictApiModel):
    thing: WannabuyThingInput
    photo: PhotoDataUrl | None = Field(
        default=None,
        description="The thing's crop of the photo, a base64 data URL of a JPEG, PNG, WebP or GIF "
        f"of at most {MAX_PHOTO_LENGTH} characters, of which the session keeps a thumbnail, or "
        "null for a thing from the chat",
    )


class WannabuyMessageInput(StrictApiModel):
    text: MessageText = Field(
        description=f"What the person says, at most {MAX_MESSAGE_LENGTH} characters"
    )


class WannabuyClose(StrictApiModel):
    outcome: Outcome = Field(
        description="`skip` when the person doesn't need the thing, `buy` when they still want it"
    )
