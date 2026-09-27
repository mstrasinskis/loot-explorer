"""Helpers for the knowledge-base tests: the fixture library, its ingestion, and embeddings that
give each text a vector of its own."""

import json
from pathlib import Path

import httpx
from langchain_core.embeddings import DeterministicFakeEmbedding
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings
from app.knowledge import ingest
from app.knowledge.chunking import ChunkSetting
from app.llm.embeddings import OpenRouterEmbeddings
from app.models import EMBEDDING_DIMENSION
from tests.helpers import EMBEDDING_USAGE, embeddings_body

LIBRARY = Path(__file__).parent / "fixtures" / "knowledge"
# One of the two settings that the eval compares. Every section of the library fits in a chunk.
SETTING = ChunkSetting(size=500, overlap=50)
# Seeded by each text, so that a text always gets the same vector
FAKE_EMBEDDINGS = DeterministicFakeEmbedding(size=EMBEDDING_DIMENSION)


def embed_with_fake_vectors(request: httpx.Request) -> httpx.Response:
    """Answer an embeddings request with each text's vector from FAKE_EMBEDDINGS, and usage."""
    texts = json.loads(request.content)["input"]
    vectors = FAKE_EMBEDDINGS.embed_documents(texts)
    return httpx.Response(200, json=embeddings_body(*vectors, usage=EMBEDDING_USAGE))


async def ingest_library(
    engine: AsyncEngine,
    settings: Settings,
    library: Path = LIBRARY,
    setting: ChunkSetting = SETTING,
    *,
    model: str | None = None,
) -> int:
    """Run the ingestion command's `run()`, and return its exit status."""
    async with httpx.AsyncClient() as http_client:
        embeddings = OpenRouterEmbeddings(http_client, settings)
        if model is not None:
            # The catalog lists one embedding model, so Settings accepts no other.
            embeddings.model = model
        return await ingest.run(engine, embeddings, library, setting)
