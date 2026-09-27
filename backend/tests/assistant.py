"""Helpers for the assistant tests: the seed catalog in an account, a tool context on the test
database, and the fixture library in the knowledge-base store."""

import uuid
from functools import partial

import httpx
import respx
from langchain_postgres import PGVectorStore
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app import seed
from app.accounts.service import find_account
from app.assistant.tools import ToolContext, Trace
from app.config import Settings
from app.knowledge import ingest
from app.knowledge.chunking import chunk_library
from app.knowledge.store import open_store
from app.llm.embeddings import OpenRouterEmbeddings
from app.schemas import Usage
from tests.conftest import joined_session
from tests.helpers import EMBEDDING_MODEL
from tests.knowledge import LIBRARY, SETTING, embed_with_fake_vectors

EMBEDDING_USAGE_RECORD = Usage(
    model=EMBEDDING_MODEL,
    prompt_tokens=12,
    completion_tokens=0,
    total_tokens=12,
    cost_cents=0.000024,
)


async def load_seed_account(db_connection: AsyncConnection, settings: Settings) -> uuid.UUID:
    """The seed catalog in a new account, embedded by the mocked route of `embeddings_route`."""
    async with joined_session(db_connection) as session, httpx.AsyncClient() as http_client:
        embeddings = OpenRouterEmbeddings(http_client, settings)
        token = await seed.load_seed(session, settings.photo_dir, embeddings)
        account = await find_account(session, token)
    assert account is not None
    return account.id


def make_context(
    db_connection: AsyncConnection,
    account_id: uuid.UUID,
    embeddings: OpenRouterEmbeddings,
    store: PGVectorStore | None = None,
) -> ToolContext:
    """A context whose tools open sessions in the test's transaction."""
    return ToolContext(
        partial(joined_session, db_connection),
        account_id,
        embeddings,
        store,  # type: ignore[arg-type]  # only the knowledge-base search needs it
        Trace(),
    )


async def ingest_fixture_library(
    knowledge_engine: AsyncEngine, embeddings: OpenRouterEmbeddings, embeddings_route: respx.Route
) -> PGVectorStore:
    """The fixture library in the store, ingested with fake vectors. A question then gets a
    fake vector of its own too."""
    embeddings_route.mock(side_effect=embed_with_fake_vectors)
    chunks = chunk_library(LIBRARY, SETTING)
    await ingest.ingest(knowledge_engine, embeddings, chunks, ingest.IngestCounts())
    return await open_store(knowledge_engine, embeddings)
