"""The API models of decluttering: the target of a session, an item that other items could
replace, with the replacements the search found and the assessment, the sessions with their
turns and the events of a start, and the trials with their actions."""

import uuid
from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, ConfigDict, Field, Strict, StringConstraints
from pydantic_core import PydanticCustomError

from app.assistant.schemas import MAX_MESSAGE_LENGTH
from app.catalog.fields import MAX_NOTE_LENGTH, NotBlank, Storable
from app.errors import ErrorDetail
from app.schemas import ApiModel, IsoDate, StrictApiModel, Usage

# The note that "needed" writes on the item, which the person's words complete
NEED_NOTE_PREFIX = "Needed during the trial on {date}: "
MAX_NEED_LENGTH = MAX_NOTE_LENGTH - len(NEED_NOTE_PREFIX.format(date=date(2026, 1, 1).isoformat()))
NeedText = Annotated[str, StringConstraints(max_length=MAX_NEED_LENGTH), Storable, NotBlank]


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


class MatchedFunction(ApiModel):
    """A function of the target and a function of a replacement that lies near it, by their
    vectors (docs/adr/0022-item-functions.md)."""

    function: str = Field(description="A function of the target")
    replacement_function: str = Field(description="The replacement's function that lies near it")
    similarity: float = Field(description="Their cosine similarity, 0 to 1")


class Replacement(ApiModel):
    """An item that could replace the target, as the search found it."""

    item_id: uuid.UUID
    matches: list[MatchedFunction] = Field(
        description="The target's functions that one of its own lies near, the nearest first, "
        "one per function"
    )


class CoveredFunction(ApiModel):
    """A function of the target that replacements cover, as the assessment judged."""

    function: str = Field(description="The function, as the target lists it")
    replacement_ids: list[uuid.UUID] = Field(description="The replacements that cover it")


# Whether the target could go: the replacements cover everything that matters, most of it or
# with one doubt, or a function that matters stays uncovered.
Verdict = Literal["confident", "tentative", "none"]


class Assessment(ApiModel):
    """The assessment of the target: whether its replacements cover what it does for the
    person, as the model judged it from the functions and the notes."""

    verdict: Verdict = Field(
        description="`confident` when the replacements cover everything that matters, "
        "`tentative` when they cover most of it or a doubt remains, `none` when a function that "
        "matters stays uncovered"
    )
    why: str = Field(
        description="What the replacements cover and what would be lost, for the person"
    )
    covered: list[CoveredFunction] = Field(
        description="The target's functions that the replacements cover, each with those that "
        "cover it"
    )
    uncovered: list[str] = Field(
        description="The functions that matter to the person and no replacement covers"
    )
    doubt: str | None = Field(
        description="The question to ask the person before being sure, or null"
    )


class Target(ApiModel):
    """The item a session is on: the replacements that the search found, and the assessment."""

    item_id: uuid.UUID
    replacements: list[Replacement] = Field(
        description="The items that could replace it, those that cover the most of its "
        "functions first"
    )
    assessment: Assessment


class SavedNote(ApiModel):
    """A note that the agent saved during the turn, with the source `decluttering`."""

    text: str
    item_id: uuid.UUID | None = Field(
        description="The item the note is on, or null for a note about the person"
    )
    related_item_id: uuid.UUID | None = Field(description="The item the note links to, or null")


class StartedTrial(ApiModel):
    """A trial that the agent started during the turn, once the person agreed."""

    id: uuid.UUID
    item_id: uuid.UUID
    ends_on: date = Field(description="The last day of the trial, YYYY-MM-DD")
    substitutes: str = Field(description="The names of the substitutes, or empty")


class DeclutteringTurn(ApiModel):
    """One turn of the agent: its reply, its question, and what its tools wrote."""

    reply: str = Field(description="The answer, in plain text")
    question: str | None = Field(
        description="One question, when its answer can change the decision. Null otherwise."
    )
    saved_notes: list[SavedNote] = Field(description="The notes the agent saved, in call order")
    trials: list[StartedTrial] = Field(description="The trials the agent started, in call order")


class DeclutteringTurnResult(DeclutteringTurn):
    """The turn that a message gets, with what the request billed."""

    usage: Usage | None = Field(
        description="The sum over the turn's model calls, under the chat model's name. Null when "
        "the provider billed nothing."
    )


class DeclutteringMessage(ApiModel):
    """One exchange of a session: what the person said, the agent's turn on it, and what the
    turn billed."""

    # A stored exchange without its usage reads as null, and the API always sends the field.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    text: str = Field(description="The person's message. The first one opens the session.")
    turn: DeclutteringTurn
    usage: Usage | None = Field(
        default=None,
        description="The sum over the turn's model calls, under the chat model's name. Null when "
        "the provider billed nothing, or the exchange was stored without it.",
    )


# What the person decided when closing a session: to keep the item, which no run targets again
# until the item is edited, or to skip it, which no run targets again for a while.
SessionOutcome = Literal["keep", "skip"]


class DeclutteringSessionSummary(ApiModel):
    """A session as the list shows it."""

    id: uuid.UUID
    status: Literal["open", "closed"]
    created_at: int = Field(description="Unix milliseconds")
    updated_at: int = Field(description="Unix milliseconds, of the last turn or the close")
    target: Target = Field(
        description="The item the session is on, with the replacements and the assessment as "
        "they were when the session started"
    )
    outcome: SessionOutcome | None = Field(
        description="What the person decided when closing the session: `keep` or `skip`. Null "
        "for a session closed without a decision, or still open."
    )


class DeclutteringSession(DeclutteringSessionSummary):
    """A session with its turns, the opening turn first."""

    messages: list[DeclutteringMessage]


class DeclutteringSessionResult(DeclutteringSession):
    """The session that a start returns, with what the start billed."""

    usage: Usage | None = Field(
        description="The sum over the start's model calls, the assessment's and the opening "
        "turn's, under the chat model's name. Null when the provider billed nothing, or the "
        "start found an open session on the item."
    )


class DeclutteringSessionList(ApiModel):
    sessions: list[DeclutteringSessionSummary] = Field(
        description="The open sessions first, the last updated at the top of each part"
    )


def _check_unique_item_ids(value: list[uuid.UUID]) -> list[uuid.UUID]:
    if len(set(value)) < len(value):
        raise PydanticCustomError("repeated_item", "An item is listed twice")
    return value


# An item's ID as a request writes it, a string, which strict mode would otherwise refuse
ItemId = Annotated[uuid.UUID, Strict(False)]


class DeclutteringSessionStart(StrictApiModel):
    """The items a session may be on, when the run is not over the whole catalog."""

    item_ids: Annotated[list[ItemId], AfterValidator(_check_unique_item_ids)] | None = Field(
        default=None,
        min_length=1,
        description="The items to look at, the account's own, each once. One item is the "
        "session's target, whatever the assessment says of it; among several, as among the "
        "whole catalog without a body, the run picks the target. Null for the whole catalog.",
    )


class DeclutteringSessionClose(StrictApiModel):
    outcome: SessionOutcome | None = Field(
        default=None,
        description="What the person decided: `keep` the item, or `skip` it for now. Null, or "
        "no body, closes the session without a decision.",
    )


class DeclutteringMessageInput(StrictApiModel):
    text: MessageText = Field(
        description=f"What the person says, at most {MAX_MESSAGE_LENGTH} characters"
    )


class DeclutteringStepEvent(ApiModel):
    """A step of a start that has begun, sent while the run goes on."""

    type: Literal["step"]
    step: Literal["replacements", "assessment", "opening"] = Field(
        description="`replacements`, the search for the items that other items could replace, "
        "`assessment`, the model call that judges them, and `opening`, the session's first turn"
    )


class DeclutteringSessionEvent(ApiModel):
    """The last event of a start that opened a session, or found one open on the item."""

    type: Literal["session"]
    session: DeclutteringSessionResult


class DeclutteringNothingEvent(ApiModel):
    """The last event of a start that opened no session: nothing stands out."""

    type: Literal["nothing"]
    reason: Literal["no_replacements", "no_recommendation"] = Field(
        description="`no_replacements` when no item that a session could be on has a "
        "replacement among the others, so the model was not called; `no_recommendation` when "
        "the assessment found no item whose replacements cover it"
    )
    usage: Usage | None = Field(description="What the assessment billed, or null")


class DeclutteringErrorEvent(ApiModel):
    """The last event of a start that failed, with the API's error body."""

    type: Literal["error"]
    error: ErrorDetail
    usage: Usage | None = Field(description="Null unless the provider billed the start")


DeclutteringStartEvent = Annotated[
    DeclutteringStepEvent
    | DeclutteringSessionEvent
    | DeclutteringNothingEvent
    | DeclutteringErrorEvent,
    Field(discriminator="type"),
]


class Trial(ApiModel):
    """A trial that is running: the person lives without the item until a day, with the
    substitutes they named."""

    id: uuid.UUID
    item_id: uuid.UUID
    item_name: str
    item_thumbnail: str | None = Field(
        description="The item's thumbnail, a `data:image/jpeg;base64,…` URL, or null"
    )
    started_at: int = Field(description="Unix milliseconds")
    ends_on: date = Field(description="The last day of the trial, YYYY-MM-DD")
    substitutes: str = Field(
        description="What stands in for the item, in the person's words, or empty"
    )


class TrialList(ApiModel):
    trials: list[Trial] = Field(description="The active trials, the one that ends first at the top")


class TrialNeed(StrictApiModel):
    what: NeedText = Field(
        description=f"What the item was needed for, at most {MAX_NEED_LENGTH} characters, which "
        "the note on the item quotes after the date"
    )


class TrialExtension(StrictApiModel):
    ends_on: IsoDate = Field(
        description="The new last day, YYYY-MM-DD, after today and at most a year ahead"
    )


class TrialEnd(StrictApiModel):
    outcome: Literal["keep", "part"] = Field(
        description="The person's decision: keep the item, or part with it. The item stays in the "
        "catalog either way."
    )
