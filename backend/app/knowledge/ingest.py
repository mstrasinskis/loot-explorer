"""Make knowledge_chunks match the library in knowledge/.

Run `uv run python -m app.knowledge.ingest` on a migrated database after a change to the library,
to the chunker or to EMBEDDING_MODEL. It embeds only the chunks that the table lacks, so a second
run changes nothing and calls no model. Otherwise it spends credits, and it prints counts, tokens
and cost. The library belongs to no account, so no usage is recorded.
"""

import argparse
import asyncio
import hashlib
import sys
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import httpx
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings
from app.db import create_engine
from app.errors import ApiError
from app.knowledge.chunking import (
    CHUNK_SETTING,
    LIBRARY_DIR,
    Chunk,
    ChunkSetting,
    LibraryError,
    chunk_library,
)
from app.knowledge.store import open_store
from app.llm.embeddings import MAX_TEXTS_PER_REQUEST, OpenRouterEmbeddings
from app.models import KnowledgeChunk
from app.schemas import Usage

# Fixed, so that a chunk gets the same ID on every run
CHUNK_ID_NAMESPACE = uuid.UUID("eafd06ff-0ded-4207-b3bf-dbf1df5211c8")


def chunk_id(chunk: Chunk, model: str) -> uuid.UUID:
    """The chunk's ID, from the embedding model, the chunker version, the document path and the
    content's SHA-256. The same chunk always gets the same ID, and a changed chunk a new one."""
    digest = hashlib.sha256(chunk.content.encode()).hexdigest()
    return uuid.uuid5(
        CHUNK_ID_NAMESPACE, "\n".join([model, chunk.chunker_version, chunk.document_path, digest])
    )


@dataclass
class IngestCounts:
    """What an ingestion did, for its summary."""

    documents: int = 0
    chunks: int = 0
    added: int = 0
    deleted: int = 0
    requests: int = 0
    tokens: int = 0
    cost_cents: float = 0.0

    def add_usage(self, usage: Usage) -> None:
        self.tokens += usage.total_tokens
        self.cost_cents += usage.cost_cents


def summary(counts: IngestCounts) -> str:
    return "\n".join(
        [
            f"Documents: {counts.documents}",
            f"Chunks: {counts.chunks}",
            f"Added: {counts.added}",
            f"Deleted: {counts.deleted}",
            f"Requests: {counts.requests}",
            f"Tokens: {counts.tokens}",
            f"Cost: {counts.cost_cents:.6f} cents",
        ]
    )


async def ingest(
    engine: AsyncEngine,
    embeddings: OpenRouterEmbeddings,
    chunks: Sequence[Chunk],
    counts: IngestCounts,
) -> None:
    """Make knowledge_chunks hold exactly `chunks`. It embeds and adds the chunks that the table
    lacks, then deletes the ones that no document produces any more. It adds to `counts`.

    Two chunks with the same ID raise LibraryError, before any change. A failed request raises
    its ApiError, after adding what it billed to `counts`. The chunks of the earlier requests
    stay, and nothing is deleted.
    """
    chunks_by_id: dict[uuid.UUID, Chunk] = {}
    for chunk in chunks:
        id_ = chunk_id(chunk, embeddings.model)
        if id_ in chunks_by_id:
            section = chunk.section_path or "its introduction"
            raise LibraryError(f"{chunk.document_path} has two chunks with one text, in {section}.")
        chunks_by_id[id_] = chunk
    counts.documents = len({chunk.document_path for chunk in chunks})
    counts.chunks = len(chunks)
    async with engine.connect() as connection:
        stored = set(await connection.scalars(select(KnowledgeChunk.id)))

    store = await open_store(engine, embeddings)
    missing = [(id_, chunk) for id_, chunk in chunks_by_id.items() if id_ not in stored]
    for start in range(0, len(missing), MAX_TEXTS_PER_REQUEST):
        batch = missing[start : start + MAX_TEXTS_PER_REQUEST]
        texts = [chunk.content for _, chunk in batch]
        counts.requests += 1
        try:
            vectors, usage = await embeddings.embed(texts, input_type="document")
        except ApiError as error:
            if error.usage is not None:
                counts.add_usage(error.usage)
            raise
        if usage is not None:
            counts.add_usage(usage)
        await store.aadd_embeddings(
            texts,
            vectors,
            metadatas=[chunk.metadata() for _, chunk in batch],
            ids=[str(id_) for id_, _ in batch],
        )
        counts.added += len(batch)

    stale = sorted(stored - chunks_by_id.keys())
    if stale:
        await store.adelete(ids=[str(id_) for id_ in stale])
        counts.deleted = len(stale)


async def run(
    engine: AsyncEngine,
    embeddings: OpenRouterEmbeddings,
    library_dir: Path = LIBRARY_DIR,
    setting: ChunkSetting = CHUNK_SETTING,
) -> int:
    """Chunk the library and ingest it, print the summary, and return the exit status."""
    counts = IngestCounts()
    status = 0
    try:
        await ingest(engine, embeddings, chunk_library(library_dir, setting), counts)
    except LibraryError as error:
        print(f"Nothing was ingested: {error}", file=sys.stderr)
        status = 1
    except ApiError as error:
        print(f"Embedding failed, so the ingestion stopped: {error.message}", file=sys.stderr)
        status = 1
    except SQLAlchemyError as error:
        # Only the type, as in the backfill
        print(
            f"The database failed, so the ingestion stopped: {type(error).__name__}",
            file=sys.stderr,
        )
        status = 1
    print(summary(counts))
    return status


async def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.knowledge.ingest",
        description="Make the knowledge base match the library in knowledge/. "
        "Embedding the new chunks spends OpenRouter credits.",
    )
    parser.parse_args()
    settings = Settings()
    engine = create_engine(settings)
    try:
        async with httpx.AsyncClient() as http_client:
            return await run(engine, OpenRouterEmbeddings(http_client, settings))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
