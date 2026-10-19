"""The knowledge-base search on the test database: its results and usage, the question's
embedding, the full-text and vector channels, the kind of document that a search stays within,
and the chunks that the ingestion deleted."""

import json
from collections.abc import AsyncIterator, Callable

import httpx
import pytest
import respx
from langchain_postgres import PGVectorStore
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings
from app.knowledge import ingest
from app.knowledge.chunking import chunk_library
from app.knowledge.ingest import chunk_id
from app.knowledge.search import KnowledgeResult, search_knowledge
from app.knowledge.store import open_store
from app.llm.embeddings import OpenRouterEmbeddings
from app.schemas import Usage
from tests.helpers import EMBEDDING_MODEL, embeddings_body
from tests.knowledge import FAKE_EMBEDDINGS, LIBRARY, SETTING, embed_with_fake_vectors

pytestmark = pytest.mark.anyio

CHUNKS = chunk_library(LIBRARY, SETTING)
BY_SECTION = {(chunk.document_path, chunk.section_path): chunk for chunk in CHUNKS}
HELP_CHUNKS = {chunk_id(chunk, EMBEDDING_MODEL) for chunk in CHUNKS if chunk.kind == "help"}


@pytest.fixture
async def embeddings(make_settings: Callable[..., Settings]) -> AsyncIterator[OpenRouterEmbeddings]:
    async with httpx.AsyncClient() as http_client:
        yield OpenRouterEmbeddings(http_client, make_settings())


@pytest.fixture
async def store(
    knowledge_engine: AsyncEngine,
    embeddings: OpenRouterEmbeddings,
    embeddings_route: respx.Route,
) -> PGVectorStore:
    """A store on the fixture library, ingested with fake vectors. A question gets its own fake
    vector too, which no chunk is near."""
    embeddings_route.mock(side_effect=embed_with_fake_vectors)
    await ingest.ingest(knowledge_engine, embeddings, CHUNKS, ingest.IngestCounts())
    embeddings_route.reset()
    return await open_store(knowledge_engine, embeddings)


async def test_a_result_names_its_chunk_and_the_questions_usage_comes_back(
    store: PGVectorStore, embeddings: OpenRouterEmbeddings, embeddings_route: respx.Route
) -> None:
    results, usage = await search_knowledge(store, embeddings, "mesh rack")

    rack = BY_SECTION["wool-care.md", "Drying wool > Drying on a rack"]
    assert results[0] == KnowledgeResult(
        chunk_id=chunk_id(rack, EMBEDDING_MODEL),
        document_path="wool-care.md",
        kind="advice",
        title="Caring for wool sweaters",
        section_path="Drying wool > Drying on a rack",
        content=rack.content,
    )
    assert len(results) == 5
    assert usage == Usage(
        model=EMBEDDING_MODEL,
        prompt_tokens=12,
        completion_tokens=0,
        total_tokens=12,
        cost_cents=0.000024,
    )
    [call] = embeddings_route.calls
    assert json.loads(call.request.content) == {
        "model": EMBEDDING_MODEL,
        "input": ["mesh rack"],
        "input_type": "query",
    }


async def test_each_search_matches_the_words_of_its_own_question(
    store: PGVectorStore, embeddings: OpenRouterEmbeddings
) -> None:
    # Only one chunk holds all the words of each question.
    first, _ = await search_knowledge(store, embeddings, "mesh rack")
    second, _ = await search_knowledge(store, embeddings, "spare phone")

    assert first[0].section_path == "Drying wool > Drying on a rack"
    assert second[0].section_path == "Storing a spare phone"


async def test_the_vector_channel_finds_a_chunk_without_the_words_of_the_question(
    store: PGVectorStore, embeddings: OpenRouterEmbeddings, embeddings_route: respx.Route
) -> None:
    drying = BY_SECTION["wool-care.md", "Drying wool"]
    # The question's vector is the chunk's, and no chunk holds "jumper".
    question_vector = FAKE_EMBEDDINGS.embed_query(drying.content)
    embeddings_route.mock(return_value=httpx.Response(200, json=embeddings_body(question_vector)))

    results, _ = await search_knowledge(store, embeddings, "How should a jumper dry?")

    assert results[0].chunk_id == chunk_id(drying, EMBEDDING_MODEL)


async def test_k_limits_the_results(store: PGVectorStore, embeddings: OpenRouterEmbeddings) -> None:
    results, _ = await search_knowledge(store, embeddings, "wool", k=2)

    assert len(results) == 2


async def test_a_kind_keeps_the_search_within_its_documents(
    store: PGVectorStore, embeddings: OpenRouterEmbeddings
) -> None:
    # Only the help says "bin" and "deletes", and only the advice says "wool".
    help_results, _ = await search_knowledge(store, embeddings, "bin deletes", kind="help")
    advice_results, _ = await search_knowledge(store, embeddings, "wool", kind="advice")

    assert [(r.document_path, r.section_path, r.kind) for r in help_results] == [
        ("help/using-the-chat.md", "Deleting a thing", "help"),
        ("help/using-the-chat.md", "Sending a message", "help"),
    ]
    assert len(advice_results) == 5
    assert {r.kind for r in advice_results} == {"advice"}
    assert not HELP_CHUNKS & {r.chunk_id for r in advice_results}


async def test_a_question_in_another_language_still_gets_the_help(
    store: PGVectorStore, embeddings: OpenRouterEmbeddings
) -> None:
    # The full-text channel has no word of the help to match: the vector channel alone answers,
    # and the kind still keeps the search within the help.
    results, _ = await search_knowledge(store, embeddings, "Как удалить вещь?", kind="help")

    assert {r.chunk_id for r in results} == HELP_CHUNKS


async def test_a_chunk_that_the_ingestion_deleted_is_not_found(
    knowledge_engine: AsyncEngine, store: PGVectorStore, embeddings: OpenRouterEmbeddings
) -> None:
    # The help document left the library: the ingestion deletes its chunks.
    advice = [chunk for chunk in CHUNKS if chunk.kind == "advice"]
    await ingest.ingest(knowledge_engine, embeddings, advice, ingest.IngestCounts())

    help_results, _ = await search_knowledge(store, embeddings, "bin deletes", kind="help")
    all_results, _ = await search_knowledge(store, embeddings, "bin deletes", k=10)

    assert help_results == []
    assert not HELP_CHUNKS & {r.chunk_id for r in all_results}
    assert len(all_results) == 6
