"""The knowledge-base search on the test database: its results, the full-text and vector
channels, the kind of document that a search stays within, and the chunks that the ingestion
deleted."""

from collections.abc import AsyncIterator, Callable

import httpx
import pytest
import respx
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings
from app.knowledge import ingest
from app.knowledge.chunking import Kind, chunk_library
from app.knowledge.ingest import chunk_id
from app.knowledge.search import KnowledgeResult, search_by_vector
from app.knowledge.store import KnowledgeStore
from app.llm.embeddings import OpenRouterEmbeddings
from tests.helpers import EMBEDDING_MODEL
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
    db_engine: AsyncEngine,
    embeddings: OpenRouterEmbeddings,
    embeddings_route: respx.Route,
) -> KnowledgeStore:
    """A store on the fixture library, ingested with fake vectors."""
    embeddings_route.mock(side_effect=embed_with_fake_vectors)
    await ingest.ingest(db_engine, embeddings, CHUNKS, ingest.IngestCounts())
    return KnowledgeStore(db_engine)


async def search(
    store: KnowledgeStore, question: str, k: int = 5, kind: Kind | None = None
) -> list[KnowledgeResult]:
    """The search for `question` with its own fake vector, which no chunk is near."""
    return await search_by_vector(store, question, FAKE_EMBEDDINGS.embed_query(question), k, kind)


async def test_a_result_names_its_chunk(store: KnowledgeStore) -> None:
    results = await search(store, "mesh rack")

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


async def test_each_search_matches_the_words_of_its_own_question(store: KnowledgeStore) -> None:
    # Only one chunk holds all the words of each question.
    first = await search(store, "mesh rack")
    second = await search(store, "spare phone")

    assert first[0].section_path == "Drying wool > Drying on a rack"
    assert second[0].section_path == "Storing a spare phone"


async def test_the_vector_channel_finds_a_chunk_without_the_words_of_the_question(
    store: KnowledgeStore,
) -> None:
    drying = BY_SECTION["wool-care.md", "Drying wool"]
    # The question's vector is the chunk's, and no chunk holds "jumper".
    question_vector = FAKE_EMBEDDINGS.embed_query(drying.content)

    results = await search_by_vector(store, "How should a jumper dry?", question_vector)

    assert results[0].chunk_id == chunk_id(drying, EMBEDDING_MODEL)


async def test_k_limits_the_results(store: KnowledgeStore) -> None:
    results = await search(store, "wool", k=2)

    assert len(results) == 2


async def test_a_kind_keeps_the_search_within_its_documents(store: KnowledgeStore) -> None:
    # Only the help says "bin" and "deletes", and only the advice says "wool".
    help_results = await search(store, "bin deletes", kind="help")
    advice_results = await search(store, "wool", kind="advice")

    assert [(r.document_path, r.section_path, r.kind) for r in help_results] == [
        ("help/using-the-chat.md", "Deleting a thing", "help"),
        ("help/using-the-chat.md", "Sending a message", "help"),
    ]
    assert len(advice_results) == 5
    assert {r.kind for r in advice_results} == {"advice"}
    assert not HELP_CHUNKS & {r.chunk_id for r in advice_results}


async def test_a_question_in_another_language_still_gets_the_help(store: KnowledgeStore) -> None:
    # The full-text channel has no word of the help to match: the vector channel alone answers,
    # and the kind still keeps the search within the help.
    results = await search(store, "Как удалить вещь?", kind="help")

    assert {r.chunk_id for r in results} == HELP_CHUNKS


async def test_a_chunk_that_the_ingestion_deleted_is_not_found(
    db_engine: AsyncEngine, store: KnowledgeStore, embeddings: OpenRouterEmbeddings
) -> None:
    # The help document left the library: the ingestion deletes its chunks.
    advice = [chunk for chunk in CHUNKS if chunk.kind == "advice"]
    await ingest.ingest(db_engine, embeddings, advice, ingest.IngestCounts())

    help_results = await search(store, "bin deletes", kind="help")
    all_results = await search(store, "bin deletes", k=10)

    assert help_results == []
    assert not HELP_CHUNKS & {r.chunk_id for r in all_results}
    assert len(all_results) == 6
