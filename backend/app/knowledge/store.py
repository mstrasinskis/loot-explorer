"""The knowledge-base store (ADR-0033): the chunks in `knowledge_chunks`, each with its vector as
bytes, and their text in `knowledge_chunks_fts`, an FTS5 table under Porter stemming, which the
migration creates. The store reads the two channels of the hybrid search, the nearest vectors
and the full-text matches, and app/knowledge/search.py fuses them.
"""

import re
import uuid
from collections.abc import Sequence
from typing import Annotated

import numpy as np
from fastapi import Depends, Request
from sqlalchemy import Column, MetaData, Row, Table, Text, Uuid, delete, insert, select, text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.knowledge.chunking import Chunk, Kind
from app.models import KnowledgeChunk

# Kept by the search eval, as docs/architecture.md records under "Store and search".
RRF_K = 60
FULL_TEXT_DEPTH = 20
VECTOR_DEPTH = 20

# A chunk's vector as the table keeps it
VECTOR_TYPE = "<f4"

# The full-text index. It has a metadata of its own, so that Alembic and the models leave it to
# the migration, which creates it as a virtual table.
_INDEX = Table(
    "knowledge_chunks_fts",
    MetaData(),
    Column("content", Text),
    Column("chunk_id", Uuid),
    Column("kind", Text),
)

# FTS5 drops no stop words, so the query drops them: the words that match nearly every chunk and
# so say nothing about a question. The list is the one of PostgreSQL's English text search.
STOP_WORDS = frozenset(
    """
    i me my myself we our ours ourselves you your yours yourself yourselves he him his himself
    she her hers herself it its itself they them their theirs themselves what which who whom
    this that these those am is are was were be been being have has had having do does did
    doing a an the and but if or because as until while of at by for with about against between
    into through during before after above below to from up down in out on off over under again
    further then once here there when where why how all any both each few more most other some
    such no nor not only own same so than too very s t can will just don should now
    """.split()  # noqa: SIM905, a list of 127 literals would be as many lines
)

_WORD = re.compile(r"[^\W_]+")


def full_text_query(question: str) -> str | None:
    """The FTS5 query of a question: its words but the stop words, each as a string, so that
    nothing in the question is query syntax. A chunk must contain every one of them, by its
    stem. None for a question of stop words alone, which matches nothing."""
    words = [word for word in _WORD.findall(question.lower()) if word not in STOP_WORDS]
    return " ".join(f'"{word}"' for word in words) or None


class KnowledgeStore:
    """The chunks of the library, on the app's engine. Each write is a transaction of its own,
    over the table and the full-text index together."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def ids(self) -> set[uuid.UUID]:
        async with self._engine.connect() as connection:
            return set(await connection.scalars(select(KnowledgeChunk.id)))

    async def add(self, chunks: Sequence[tuple[uuid.UUID, Chunk, Sequence[float]]]) -> None:
        """Add the chunks, each under its ID with its vector."""
        async with self._engine.begin() as connection:
            await connection.execute(
                insert(KnowledgeChunk),
                [
                    {
                        "id": id_,
                        "content": chunk.content,
                        "embedding": np.asarray(vector, dtype=VECTOR_TYPE).tobytes(),
                        **chunk.metadata(),
                    }
                    for id_, chunk, vector in chunks
                ],
            )
            await connection.execute(
                insert(_INDEX),
                [
                    {"content": chunk.content, "chunk_id": id_, "kind": chunk.kind}
                    for id_, chunk, _ in chunks
                ],
            )

    async def delete(self, ids: Sequence[uuid.UUID]) -> None:
        async with self._engine.begin() as connection:
            await connection.execute(delete(KnowledgeChunk).where(KnowledgeChunk.id.in_(ids)))
            await connection.execute(delete(_INDEX).where(_INDEX.c.chunk_id.in_(ids)))

    async def nearest(
        self, vector: Sequence[float], depth: int, kind: Kind | None = None
    ) -> list[uuid.UUID]:
        """The `depth` chunks of `kind`, or of both kinds, whose vectors lie nearest to `vector`
        by cosine distance, nearest first. Every vector is compared, in numpy."""
        query = select(KnowledgeChunk.id, KnowledgeChunk.embedding).order_by(KnowledgeChunk.id)
        if kind is not None:
            query = query.where(KnowledgeChunk.kind == kind)
        async with self._engine.connect() as connection:
            rows = (await connection.execute(query)).all()
        if not rows:
            return []
        matrix = np.stack([np.frombuffer(row.embedding, dtype=VECTOR_TYPE) for row in rows])
        question = np.asarray(vector, dtype=VECTOR_TYPE)
        # A zero vector has no direction: its distance is NaN, which sorts last.
        with np.errstate(divide="ignore", invalid="ignore"):
            distances = 1 - (matrix @ question) / (
                np.linalg.norm(matrix, axis=1) * np.linalg.norm(question)
            )
        return [rows[index].id for index in np.argsort(distances, kind="stable")[:depth]]

    async def matching(
        self, question: str, depth: int, kind: Kind | None = None
    ) -> list[uuid.UUID]:
        """The `depth` chunks of `kind`, or of both kinds, that hold every word of the question
        but its stop words, the best match first, as FTS5 ranks them."""
        words = full_text_query(question)
        if words is None:
            return []
        query = (
            select(_INDEX.c.chunk_id)
            .where(_INDEX.c.content.match(words))
            # The index's own ranking, BM25, best first
            .order_by(text("rank"))
            .limit(depth)
        )
        if kind is not None:
            query = query.where(_INDEX.c.kind == kind)
        async with self._engine.connect() as connection:
            return list(await connection.scalars(query))

    async def read(
        self, ids: Sequence[uuid.UUID]
    ) -> list[Row[tuple[uuid.UUID, str, str, str, str, str]]]:
        """The chunks with `ids`, in their order: the ID, the document's path, its kind and its
        title, the section path and the content."""
        query = select(
            KnowledgeChunk.id,
            KnowledgeChunk.document_path,
            KnowledgeChunk.kind,
            KnowledgeChunk.title,
            KnowledgeChunk.section_path,
            KnowledgeChunk.content,
        ).where(KnowledgeChunk.id.in_(ids))
        async with self._engine.connect() as connection:
            by_id = {row.id: row for row in await connection.execute(query)}
        return [by_id[id_] for id_ in ids if id_ in by_id]


def get_knowledge_store(request: Request) -> KnowledgeStore:
    return request.app.state.knowledge_store


KnowledgeStoreDep = Annotated[KnowledgeStore, Depends(get_knowledge_store)]
