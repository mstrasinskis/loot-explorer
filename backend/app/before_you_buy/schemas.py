"""The API models of the Before you buy sessions: the session in which the agent talks a thing
over with the person, with its turns, and the bodies of its routes. The thing is in thing.py."""

import base64
import binascii
import re
import uuid
from typing import Annotated, Literal

from pydantic import AfterValidator, ConfigDict, Field, StringConstraints
from pydantic_core import PydanticCustomError

from app.assistant.schemas import MAX_MESSAGE_LENGTH, Source
from app.before_you_buy.thing import BeforeYouBuyThing, BeforeYouBuyThingInput
from app.catalog.fields import Storable
from app.schemas import ApiModel, StrictApiModel, Usage

SessionStatus = Literal["open", "closed"]
Outcome = Literal["skip", "buy"]


def _check_message_not_blank(value: str) -> str:
    if not value.strip():
        raise PydanticCustomError("blank", "A message must not be blank")
    return value


# What the person says in a session, with the assistant's limit
MessageText = Annotated[
    str,
    StringConstraints(max_length=MAX_MESSAGE_LENGTH),
    Storable,
    AfterValidator(_check_message_not_blank),
]
# The photo's crop as the frontend sends it, already small: the server makes the thumbnail.
MAX_PHOTO_LENGTH = 2_000_000
_DATA_URL = re.compile(r"data:image/[a-z]+;base64,(?P<data>[A-Za-z0-9+/]*={0,2})")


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


PhotoDataUrl = Annotated[
    str, StringConstraints(max_length=MAX_PHOTO_LENGTH), AfterValidator(_check_photo)
]


class BeforeYouBuyTurn(ApiModel):
    """A turn of the agent: its reply, the person's items that it names, the advice it draws
    on, and its question."""

    reply: str = Field(description="Plain text")
    item_ids: list[uuid.UUID] = Field(
        description="The person's items that the reply names, which the agent was shown"
    )
    sources: list[Source] = Field(description="The knowledge-base chunks that the reply draws on")
    question: str | None = Field(description="One question for the person, or null")


class BeforeYouBuyTurnResult(BeforeYouBuyTurn):
    """A turn with what its request billed."""

    usage: Usage | None = Field(
        description="The sum over the turn's model calls and its tools' embeddings, under the "
        "chat model's name. Null when the provider billed nothing."
    )


class BeforeYouBuyMessage(ApiModel):
    """One exchange of a session: what the person said, the agent's turn on it, and what the
    request that made the turn billed."""

    # A stored exchange without its usage reads as null, and the API always sends the field.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    text: str = Field(description="The person's message. The first one is the app's opening line.")
    turn: BeforeYouBuyTurn
    usage: Usage | None = Field(
        default=None,
        description="The sum over the turn's model calls and its tools' embeddings, and for the "
        "opening turn the thing's embedding too, under the chat model's name. Null when the "
        "provider billed nothing, or the exchange was stored without it.",
    )


class BeforeYouBuySession(ApiModel):
    """A session on a thing, with its turns, the opening turn first."""

    id: uuid.UUID
    status: SessionStatus
    outcome: Outcome | None = Field(
        description="How the person closed the session: `skip`, they don't need the thing, or "
        "`buy`, they still want it. Null while it is open."
    )
    created_at: int = Field(description="Unix milliseconds")
    updated_at: int = Field(description="Unix milliseconds, of the last turn or the close")
    thing: BeforeYouBuyThing
    thumbnail: str | None = Field(
        description="The thing's crop of the photo, a `data:image/jpeg;base64,…` URL, or null "
        "for a thing without a photo"
    )
    messages: list[BeforeYouBuyMessage]


class BeforeYouBuySessionResult(BeforeYouBuySession):
    """The session that a start returns, with what the start billed."""

    usage: Usage | None = Field(
        description="The sum over the thing's embedding and the opening turn's model calls and "
        "embeddings, under the chat model's name. Null when the provider billed nothing."
    )


class BeforeYouBuySessionStart(StrictApiModel):
    thing: BeforeYouBuyThingInput
    photo: PhotoDataUrl | None = Field(
        default=None,
        description="The thing's crop of the photo, a base64 data URL of a JPEG, PNG, WebP or GIF "
        f"of at most {MAX_PHOTO_LENGTH} characters, of which the session keeps a thumbnail, or "
        "null for a thing from the chat",
    )


class BeforeYouBuyMessageInput(StrictApiModel):
    text: MessageText = Field(
        description=f"What the person says, at most {MAX_MESSAGE_LENGTH} characters"
    )


class BeforeYouBuyClose(StrictApiModel):
    outcome: Outcome = Field(
        description="`skip` when the person doesn't need the thing, `buy` when they still want it"
    )
