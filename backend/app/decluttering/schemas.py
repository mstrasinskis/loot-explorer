"""The API models of decluttering: what the discovery proposes, the analysis that holds it, the
sessions with their turns, and the trials with their actions."""

import uuid
from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, ConfigDict, Field, Strict, StringConstraints
from pydantic_core import PydanticCustomError

from app.assistant.schemas import MAX_MESSAGE_LENGTH
from app.catalog.fields import MAX_NOTE_LENGTH, NotBlank, Storable
from app.schemas import ApiModel, IsoDate, StrictApiModel, Usage

# A discovery needs at least this many items: a group has two.
MIN_ITEMS = 2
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


class Purpose(ApiModel):
    """One purpose that the items of a group share."""

    text: str
    inferred: bool = Field(
        description="True when no note states the purpose and the model inferred it"
    )


class DeclutteringGroup(ApiModel):
    """A hypothesis of the discovery: items that serve the same purpose, so that one of them may
    be excess. The session on the group decides that with the person."""

    title: str = Field(description="A few words")
    purposes: list[Purpose]
    why: str = Field(
        description="What the items share and why the group may hold excess, for the person"
    )
    item_ids: list[uuid.UUID] = Field(
        description="The group's items, at least two, in the model's order"
    )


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


def _check_unique_item_ids(value: list[uuid.UUID]) -> list[uuid.UUID]:
    if len(set(value)) < len(value):
        raise PydanticCustomError("repeated_item", "An item is listed twice")
    return value


# An item's ID as a request writes it, a string, which strict mode would otherwise refuse
ItemId = Annotated[uuid.UUID, Strict(False)]


class DeclutteringAnalysisInput(StrictApiModel):
    """The items to look at, when the run is not over the whole catalog."""

    item_ids: Annotated[list[ItemId], AfterValidator(_check_unique_item_ids)] = Field(
        min_length=MIN_ITEMS,
        description="The items to look at, at least two of the account's, each once, such as the "
        "ones the assistant named. Without a body, the run reads the whole catalog.",
    )


class DeclutteringAnalysis(ApiModel):
    """The account's latest analysis: when the discovery ran, on which model, what it looked at,
    its groups, and what the run billed."""

    created_at: int = Field(description="Unix milliseconds")
    model: str = Field(description="The chat model that proposed the groups")
    item_ids: list[uuid.UUID] | None = Field(
        description="The items the run looked at, when the request chose them, in its order. "
        "Null when the run read the whole catalog."
    )
    groups: list[DeclutteringGroup] = Field(
        description="The most likely excess first, at most ten. Empty when the model found none, "
        "or when the items were fewer than two"
    )
    usage: Usage | None = Field(
        description="What the run billed. Null when the provider reported no usage, or when the "
        "catalog was too small for a call"
    )


class Candidate(ApiModel):
    """One item of the group as a candidate for parting, as the agent ranked it."""

    item_id: uuid.UUID
    why: str = Field(description="Why it may be excess, for the person")
    substitute_ids: list[uuid.UUID] = Field(
        description="The items the person owns that cover its role: items of the catalog, none "
        "in a trial"
    )
    purchase: str | None = Field(description="What a substitute would need bought, or null")
    losses: str = Field(description="What living without it would cost the person")
    benefit: str = Field(description="What parting with it would give: space, money, upkeep")
    missing_information: str | None = Field(
        description="What the agent would need to know to be sure, or null"
    )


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
    """One turn of the agent: its reply with the candidates in order, its question, and what its
    tools wrote."""

    reply: str = Field(description="The answer, in plain text")
    candidates: list[Candidate] = Field(
        description="The group's items as candidates, the least meaningful loss first. Only "
        "items of the group, which the catalog still holds."
    )
    question: str | None = Field(
        description="One question, when its answer can change the order. Null otherwise."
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


class DeclutteringSessionSummary(ApiModel):
    """A session as the list shows it."""

    id: uuid.UUID
    status: Literal["open", "closed"]
    created_at: int = Field(description="Unix milliseconds")
    updated_at: int = Field(description="Unix milliseconds, of the last turn or the close")
    group: DeclutteringGroup = Field(
        description="The session's group, as the analysis proposed it when the session started"
    )


class DeclutteringSession(DeclutteringSessionSummary):
    """A session with its turns, the opening turn first."""

    messages: list[DeclutteringMessage]


class DeclutteringSessionResult(DeclutteringSession):
    """The session that a start returns, with what the opening turn billed."""

    usage: Usage | None = Field(
        description="The sum over the opening turn's model calls, under the chat model's name. "
        "Null when the provider billed nothing."
    )


class DeclutteringSessionList(ApiModel):
    sessions: list[DeclutteringSessionSummary] = Field(
        description="The open sessions first, the last updated at the top of each part"
    )


class DeclutteringSessionStart(StrictApiModel):
    group_index: int = Field(
        ge=0, description="The index of the group in the latest analysis's `groups`, from 0"
    )


class DeclutteringMessageInput(StrictApiModel):
    text: MessageText = Field(
        description=f"What the person says, at most {MAX_MESSAGE_LENGTH} characters"
    )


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
