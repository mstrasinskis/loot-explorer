"""The agent of a decluttering session: LangChain's tool-calling agent on the chat model at
the decluttering reasoning effort, with the session's write tools, the call limits, and the grounding
check of its structured turn. A turn runs on the catalog as the caller read it: the sessions
read it from the database, and evals/decluttering/chat.py keeps the synthetic collection in memory."""

import asyncio
import json
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Annotated

import httpx
from fastapi import Depends, Request
from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware, ToolCallLimitMiddleware
from langchain.agents.structured_output import ToolStrategy
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool
from openrouter.errors import OpenRouterError
from pydantic import BaseModel, Field

from app.assistant.agent import UsageMiddleware
from app.assistant.tools import Trace
from app.catalog.handles import handle, parse_handle
from app.config import Settings
from app.decluttering import schemas
from app.decluttering.prompts import DECLUTTERING_REASONING_EFFORT, build_session_prompt
from app.decluttering.rendering import ActiveTrial, CatalogItem, CatalogNote
from app.decluttering.tools import DeclutteringToolContext, DeclutteringWriter, build_tools
from app.errors import ApiError
from app.llm.chat import build_chat_model
from app.llm.openrouter import upstream_error_message

# A turn is one model call for the ranking, one more after the tools, and room for the retries
# of the structured output. The tools are few: a note or two and a trial.
MODEL_CALL_LIMIT = 4
TOOL_CALL_LIMIT = 6
# Each phase of a model call, and the whole turn. A turn reads the whole catalog and ranks with
# reasoning, so both are longer than the assistant's.
MODEL_CALL_TIMEOUT_SECONDS = 60
TURN_TIMEOUT_SECONDS = 120
# The name of a turn's root in a trace
RUN_NAME = "decluttering"
# What the person says to open the session: the agent's first turn is the ranking.
OPENING = "Start the review"


class Candidate(BaseModel):
    """One item of the group as a candidate for parting. The field descriptions are part of
    what the model reads."""

    item_id: str = Field(description="The ID of the item, such as 23K, as the catalog gives it")
    why: str = Field(description="Why it may be excess, for the person")
    substitute_ids: list[str] = Field(
        default_factory=list,
        description="The IDs of the items the person owns that cover its role, as the catalog "
        "gives them, none in a trial",
    )
    purchase: str | None = Field(
        default=None, description="What a substitute would need bought, or null"
    )
    losses: str = Field(description="What living without it would cost the person")
    benefit: str = Field(description="What parting with it would give: space, money, upkeep")
    missing_information: str | None = Field(
        default=None, description="What you would need to know to be sure, or null"
    )


class Turn(BaseModel):
    """A turn of the session. The model gives it by calling a tool of this shape, after its
    other tool calls, so it never answers in free text."""

    reply: str = Field(description="The answer, in plain text, with no IDs in it")
    candidates: list[Candidate] = Field(
        default_factory=list, description="The candidates, the least meaningful loss first"
    )
    question: str | None = Field(
        default=None, description="One question, when its answer can change the order, or null"
    )


@dataclass
class GroundedTurn:
    """A turn after the grounding check: candidates on the group's items, substitutes on the
    catalog's items that are not in a trial."""

    reply: str
    question: str | None
    candidates: list[schemas.Candidate]
    # What the check dropped, for the request log
    dropped_ids: list[str]


def ground(
    turn: Turn,
    group_ids: Iterable[uuid.UUID],
    numbers: Mapping[int, uuid.UUID],
    in_trial: Iterable[uuid.UUID],
) -> GroundedTurn:
    """Drop a candidate whose item is not in the group, and a substitute that the catalog,
    `numbers`, the item of each number, lacks, that is the candidate itself, or that is in a
    trial, one started this turn included. A text that is no handle, or whose check letter does
    not fit its digits, as a miscopied one, is dropped too."""
    group = set(group_ids)
    catalog = set(numbers.values())
    absent = set(in_trial)
    dropped: list[str] = []

    def known(text: str, among: set[uuid.UUID]) -> uuid.UUID | None:
        number = parse_handle(text)
        item_id = None if number is None else numbers.get(number)
        if item_id is not None and item_id in among:
            return item_id
        # Clipped, because it is model output.
        dropped.append(text[:36])
        return None

    candidates: list[schemas.Candidate] = []
    for candidate in turn.candidates:
        item_id = known(candidate.item_id, group)
        if item_id is None:
            continue
        substitutes: list[uuid.UUID] = []
        for text in candidate.substitute_ids:
            substitute_id = known(text, catalog - absent - {item_id})
            if substitute_id is not None and substitute_id not in substitutes:
                substitutes.append(substitute_id)
        candidates.append(
            schemas.Candidate(
                item_id=item_id,
                why=candidate.why,
                substitute_ids=substitutes,
                purchase=candidate.purchase,
                losses=candidate.losses,
                benefit=candidate.benefit,
                missing_information=candidate.missing_information,
            )
        )
    return GroundedTurn(turn.reply, turn.question, candidates, dropped)


def turn_message(turn: schemas.DeclutteringTurn, handles: Mapping[uuid.UUID, str]) -> AIMessage:
    """A turn as the agent's message in the history of a later turn: its JSON with the field
    names of the turn tool, and what the tools wrote, with the items by their handles, as the
    prompt of the later turn names them. An item that the catalog no longer holds keeps its ID,
    which no line of the prompt matches."""

    def cite(item_id: uuid.UUID | None) -> str | None:
        return None if item_id is None else handles.get(item_id, str(item_id))

    data = turn.model_dump(mode="json", by_alias=False)
    for rendered, candidate in zip(data["candidates"], turn.candidates, strict=True):
        rendered["item_id"] = cite(candidate.item_id)
        rendered["substitute_ids"] = [cite(item_id) for item_id in candidate.substitute_ids]
    for rendered, note in zip(data["saved_notes"], turn.saved_notes, strict=True):
        rendered["item_id"] = cite(note.item_id)
        rendered["related_item_id"] = cite(note.related_item_id)
    for rendered, trial in zip(data["trials"], turn.trials, strict=True):
        rendered["item_id"] = cite(trial.item_id)
    return AIMessage(json.dumps(data))


@dataclass(frozen=True)
class Catalog:
    """The catalog as a turn reads it: every item with its notes, the notes about the person,
    and the active trials."""

    items: Sequence[CatalogItem]
    profile_notes: Sequence[CatalogNote]
    trials: Sequence[ActiveTrial]

    @property
    def handles(self) -> dict[uuid.UUID, str]:
        """The handle of each item, as the prompt names it."""
        return {item.id: handle(item.number) for item in self.items}


@dataclass
class TurnResult:
    """A turn that ran: the turn as the API returns it, and what the grounding check dropped,
    for the log."""

    turn: schemas.DeclutteringTurn
    dropped_ids: list[str]


async def run_turn(
    model: BaseChatModel,
    settings: Settings,
    group: schemas.DeclutteringGroup,
    catalog: Catalog,
    today: date,
    history: list[BaseMessage],
    writer: DeclutteringWriter,
    trace: Trace,
    *,
    tracer: BaseCallbackHandler | None = None,
    run_id: uuid.UUID | None = None,
) -> TurnResult:
    """One turn of the agent on `group`, with the catalog as it is now, on the conversation
    `history`, whose last message is the person's. The tools write through `writer` as they
    run, the grounding check keeps the candidates to the group and the substitutes to the
    catalog, and the middleware notes what each model call billed in `trace`, under the kind
    `decluttering`.

    `tracer` gets the turn's callbacks: its root run, named `decluttering`, with `run_id` as its ID,
    and every model call and tool call under it (docs/adr/0015-langsmith-tracing.md).

    Raises ApiError: `call_limit_exceeded` when a limit ended the run, `invalid_model_output`
    when the model answered without the turn tool, `provider_timeout` on the turn's deadline or
    a model call's, and `provider_error` when a model call failed.
    """
    prompt = build_session_prompt(
        group, catalog.items, catalog.profile_notes, catalog.trials, today
    )
    context = DeclutteringToolContext(
        {item.id: item for item in catalog.items},
        {trial.item_id for trial in catalog.trials},
        writer,
        trace,
    )
    turn = await _run_agent(
        model, settings, prompt, history, build_tools(context), trace, tracer=tracer, run_id=run_id
    )
    grounded = ground(turn, group.item_ids, context.numbers, context.in_trial)
    result = schemas.DeclutteringTurn(
        reply=grounded.reply,
        candidates=grounded.candidates,
        question=grounded.question,
        saved_notes=[
            schemas.SavedNote(
                text=note.text, item_id=note.item_id, related_item_id=note.related_item_id
            )
            for note in context.saved_notes
        ],
        trials=[
            schemas.StartedTrial(
                id=trial.id,
                item_id=trial.item_id,
                ends_on=trial.ends_on,
                substitutes=trial.substitutes,
            )
            for trial in context.trials
        ],
    )
    return TurnResult(result, grounded.dropped_ids)


async def _run_agent(
    model: BaseChatModel,
    settings: Settings,
    prompt: str,
    history: list[BaseMessage],
    tools: list[BaseTool],
    trace: Trace,
    *,
    tracer: BaseCallbackHandler | None,
    run_id: uuid.UUID | None,
) -> Turn:
    """The agent's run, with the limits and the usage middleware, which ends in a turn or an
    ApiError."""
    agent = create_agent(
        model,
        tools=tools,
        system_prompt=prompt,
        middleware=[
            # Both end the run instead of raising, so that the run's trace stays readable.
            ModelCallLimitMiddleware(run_limit=MODEL_CALL_LIMIT, exit_behavior="end"),
            ToolCallLimitMiddleware(run_limit=TOOL_CALL_LIMIT, exit_behavior="end"),
            UsageMiddleware(trace, settings.chat_model, "decluttering"),
        ],
        # Explicit, so that the scripted model of the tests answers the way the real one does.
        response_format=ToolStrategy(Turn),
    )
    config: RunnableConfig = {"run_name": RUN_NAME, "callbacks": [tracer] if tracer else []}
    if run_id is not None:
        config["run_id"] = run_id
    try:
        async with asyncio.timeout(TURN_TIMEOUT_SECONDS):
            state = await agent.ainvoke({"messages": history}, config)
    except TimeoutError:
        raise ApiError(
            "provider_timeout", f"The agent did not answer within {TURN_TIMEOUT_SECONDS} seconds."
        ) from None
    except httpx.TimeoutException:
        raise ApiError("provider_timeout", "OpenRouter did not answer in time.") from None
    except OpenRouterError as error:
        raise ApiError(
            "provider_error", upstream_error_message(error.raw_response, settings)
        ) from error
    except httpx.HTTPError as error:
        raise ApiError(
            "provider_error", f"OpenRouter request failed: {type(error).__name__}"
        ) from error
    turn = state.get("structured_response")
    if turn is None:
        raise _no_turn_error(state["messages"], trace.model_calls)
    return turn


def _no_turn_error(messages: list[BaseMessage], model_calls: int) -> ApiError:
    """Why the run ended without a turn: a limit ended it, or the model answered without the
    turn tool. The run's messages hold every tool call the model asked for, the blocked ones
    included."""
    requested = sum(
        len(message.tool_calls) for message in messages if isinstance(message, AIMessage)
    )
    if model_calls >= MODEL_CALL_LIMIT or requested > TOOL_CALL_LIMIT:
        return ApiError("call_limit_exceeded", "The agent reached its call limit without a turn.")
    return ApiError("invalid_model_output", "The model answered without the turn tool.")


def build_decluttering_model(http_client: httpx.AsyncClient, settings: Settings) -> BaseChatModel:
    """CHAT_MODEL at the decluttering reasoning effort, with the timeout of a session's model call.
    Raises ApiError without a key."""
    return build_chat_model(
        http_client,
        settings,
        timeout_seconds=MODEL_CALL_TIMEOUT_SECONDS,
        reasoning_effort=DECLUTTERING_REASONING_EFFORT,
    )


def get_decluttering_model(request: Request) -> BaseChatModel:
    """The model that the lifespan in `app/main.py` built for the sessions, which the tests
    override. Without a key there is none, and the request fails with `not_configured`."""
    model: BaseChatModel | None = request.app.state.decluttering_model
    if model is None:
        raise ApiError("not_configured", "OPENROUTER_API_KEY is not set.")
    return model


DeclutteringModelDep = Annotated[BaseChatModel, Depends(get_decluttering_model)]
