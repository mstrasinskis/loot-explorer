"""Helpers for the assistant tests: the seed catalog in an account, a tool context on the test
database, the fixture library in the knowledge-base store, a scripted chat model, a paced one,
which holds its calls, and a chat completion with a tool call for the real client."""

import json
import os
import uuid
from collections.abc import Callable
from functools import partial
from typing import Any

import anyio
import httpx
import respx
from langchain_core.language_models import BaseChatModel
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatResult
from langchain_core.tools import BaseTool
from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app import seed
from app.assistant.schemas import AssistantResponse, Location
from app.assistant.tools import ToolContext, Trace
from app.assistant.weather import WeatherClient
from app.auth.keys import unwrap_account_key
from app.catalog.handles import handle
from app.catalog.photos import DirectoryPhotoStore
from app.config import Settings
from app.crypto import KEY_BYTES, Key
from app.knowledge import ingest
from app.knowledge.chunking import chunk_library
from app.knowledge.store import KnowledgeStore
from app.llm.chat import ChatModel
from app.llm.embeddings import OpenRouterEmbeddings
from app.schemas import Usage
from tests.conftest import db_session, new_name
from tests.helpers import CHAT_MODEL, EMBEDDING_MODEL, USAGE
from tests.knowledge import LIBRARY, SETTING, embed_with_fake_vectors
from tests.transactions import transactions
from tests.vectors import KeyedAccount, wrapping_key_of_tests

# Each seed item's number and handle by its ID, in an account that `load_seed()` filled: the
# items are numbered in the seed's order, and the models name them by their handles.
SEED_NUMBERS = {
    str(item_id): number for number, (item_id, _) in enumerate(seed.read_seed_items(), 1)
}
SEED_HANDLES = {item_id: handle(number) for item_id, number in SEED_NUMBERS.items()}

# What each scripted model call bills
CHAT_USAGE = Usage(
    model=CHAT_MODEL, prompt_tokens=100, completion_tokens=20, total_tokens=120, cost_cents=0.01
)
EMBEDDING_USAGE_RECORD = Usage(
    model=EMBEDDING_MODEL,
    prompt_tokens=12,
    completion_tokens=0,
    total_tokens=12,
    cost_cents=0.000024,
)


async def load_seed_account(db_connection: AsyncConnection, settings: Settings) -> KeyedAccount:
    """The seed catalog in a new account, embedded by the mocked route of `embeddings_route`."""
    async with db_session(db_connection) as session, httpx.AsyncClient() as http_client:
        embeddings = OpenRouterEmbeddings(http_client, settings)
        account = await seed.load_seed(
            session,
            DirectoryPhotoStore(settings.photo_dir),
            embeddings,
            wrapping_key_of_tests(),
            new_name(),
            "",
        )
        return KeyedAccount(
            account.id, unwrap_account_key(wrapping_key_of_tests(), account.id, account.wrapped_key)
        )


def stranger() -> KeyedAccount:
    """An account that the database does not hold, with a key of its own, for a context whose
    tools find nothing of the catalog."""
    return KeyedAccount(uuid.uuid4(), Key(os.urandom(KEY_BYTES)))


def make_context(
    db_connection: AsyncConnection,
    account: KeyedAccount,
    embeddings: OpenRouterEmbeddings,
    store: KnowledgeStore | None = None,
    *,
    weather: WeatherClient | None = None,
    location: Location | None = None,
    settings: Settings | None = None,
) -> ToolContext:
    """A context whose tools open sessions on the test's database. Without `weather`, the
    weather tool gets a client of its own, which respx mocks like any other, and so does the
    search for replaceable things, which needs `settings` besides."""
    return ToolContext(
        partial(db_session, db_connection),
        account.id,
        account.key,
        embeddings,
        Trace(),
        store,  # type: ignore[arg-type]  # only the knowledge-base search needs it
        weather or WeatherClient(httpx.AsyncClient()),
        httpx.AsyncClient(),
        settings,  # type: ignore[arg-type]  # only the search for replaceable things needs them
        location=location,
    )


async def ingest_fixture_library(
    db_engine: AsyncEngine, embeddings: OpenRouterEmbeddings, embeddings_route: respx.Route
) -> KnowledgeStore:
    """The fixture library in the store, ingested with fake vectors. A question then gets a
    fake vector of its own too."""
    embeddings_route.mock(side_effect=embed_with_fake_vectors)
    chunks = chunk_library(LIBRARY, SETTING)
    await ingest.ingest(db_engine, embeddings, chunks, ingest.IngestCounts())
    return KnowledgeStore(db_engine)


def as_chat_model(model: BaseChatModel | ChatModel, model_id: str = CHAT_MODEL) -> ChatModel:
    """A test's model as a use of the app gets it, under the ID of the tests' chat model, or the
    model that the app built, as it is."""
    return model if isinstance(model, ChatModel) else ChatModel(model_id, model)


class ScriptedChatModel(GenericFakeChatModel):
    """A chat model that answers with scripted messages, and accepts tools, which
    GenericFakeChatModel does not. It keeps the messages of each call and the names of the tools
    it was bound to, so that a test can see what the agent sent."""

    calls: list[list[BaseMessage]] = Field(default_factory=list)
    tool_names: list[str] = Field(default_factory=list)
    tool_choice: Any = None

    def bind_tools(
        self, tools: list[BaseTool], *, tool_choice: Any = None, **kwargs: Any
    ) -> "ScriptedChatModel":
        self.tool_names = [tool.name for tool in tools]
        self.tool_choice = tool_choice
        return self

    def _generate(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> ChatResult:
        self.calls.append(list(messages))
        transactions.check("a scripted chat model")
        return super()._generate(messages, *args, **kwargs)


class PacedChatModel(ScriptedChatModel):
    """A scripted model whose calls run on the event loop, and answer only once `ready` holds for
    their messages, within five seconds, so that a test can hold the run between its steps. It
    counts the calls that were cancelled while they waited."""

    ready: Callable[[list[BaseMessage]], bool]
    cancelled_calls: int = 0

    async def _agenerate(
        self, messages: list[BaseMessage], stop: list[str] | None = None, *args: Any, **kwargs: Any
    ) -> ChatResult:
        try:
            with anyio.fail_after(5):
                while not self.ready(messages):
                    await anyio.sleep(0.01)
        except anyio.get_cancelled_exc_class():
            self.cancelled_calls += 1
            raise
        return self._generate(messages, stop)


def scripted(*turns: AIMessage | Exception) -> ScriptedChatModel:
    """A model that answers each call with the next of `turns`, or raises it and goes on with
    the turn after."""

    def play(turn: AIMessage | Exception) -> AIMessage:
        if isinstance(turn, Exception):
            raise turn
        return turn

    # A generator would end at the raise. map() serves the next turn after it.
    return ScriptedChatModel(messages=map(play, turns))


def tool_calls(*calls: tuple[str, dict[str, Any]], billed: bool = True) -> AIMessage:
    """An assistant turn that calls tools, each `(name, arguments)`, with CHAT_USAGE."""
    message = AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": arguments, "id": uuid.uuid4().hex[:8], "type": "tool_call"}
            for name, arguments in calls
        ],
    )
    if billed:
        message.usage_metadata = {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120}
        message.response_metadata = {"cost": 0.0001}
    return message


def reply(
    text: str,
    *,
    item_ids: list[str] | None = None,
    chunk_ids: list[str] | None = None,
    question: str | None = None,
    purchase: dict[str, Any] | None = None,
    open_item: str | None = None,
) -> AIMessage:
    """An assistant turn that answers through the reply tool."""
    arguments = {
        "reply": text,
        "item_ids": item_ids or [],
        "chunk_ids": chunk_ids or [],
        "question": question,
        "purchase": purchase,
        "open_item": open_item,
    }
    return tool_calls(("AssistantReply", arguments))


def completion_with_tool_call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """A chat completion whose message calls one tool, as OpenRouter returns it."""
    return {
        "id": "gen-test",
        "object": "chat.completion",
        "created": 1_790_000_000,
        "model": CHAT_MODEL,
        "system_fingerprint": None,
        "choices": [
            {
                "index": 0,
                "finish_reason": "tool_calls",
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "type": "function",
                            "function": {"name": name, "arguments": json.dumps(arguments)},
                        }
                    ],
                },
            }
        ],
        "usage": USAGE,
    }


def plain_answer(reply: str, question: str | None = None) -> AssistantResponse:
    """An answer as the route stores it, with nothing but its reply and its question."""
    return AssistantResponse(
        reply=reply,
        question=question,
        items=[],
        sources=[],
        tool_calls=[],
        usage=None,
        needs_location=False,
        purchase=None,
        open_item_id=None,
    )
