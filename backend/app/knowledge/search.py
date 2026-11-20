"""Search the knowledge base with a hybrid search, the nearest vectors and the full-text matches
fused by Reciprocal Rank Fusion, within one kind of document, the advice on belongings or the
help with the app, or over both."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from app.knowledge.chunking import Kind
from app.knowledge.store import FULL_TEXT_DEPTH, RRF_K, VECTOR_DEPTH, KnowledgeStore
from app.llm.embeddings import OpenRouterEmbeddings
from app.schemas import Usage


@dataclass(frozen=True)
class KnowledgeResult:
    """A chunk found for a question, with what an answer needs to cite it."""

    chunk_id: uuid.UUID
    document_path: str
    kind: Kind
    title: str
    section_path: str
    # The title, the section path and the tags, then the chunk's text
    content: str


async def search_knowledge(
    store: KnowledgeStore,
    embeddings: OpenRouterEmbeddings,
    question: str,
    k: int = 5,
    kind: Kind | None = None,
) -> tuple[list[KnowledgeResult], Usage | None]:
    """The `k` chunks that match `question` best, best first, among the documents of `kind`, or
    of both kinds without one, and what its embedding billed, which the caller records for its
    account.

    Raises ApiError when the embedding fails, with the usage of a billed failure.
    """
    vectors, usage = await embeddings.embed([question], input_type="query")
    return await search_by_vector(store, question, vectors[0], k, kind), usage


async def search_by_vector(
    store: KnowledgeStore,
    question: str,
    vector: list[float],
    k: int = 5,
    kind: Kind | None = None,
) -> list[KnowledgeResult]:
    """The `k` chunks that match `question` best, with `vector` as its embedding, among the
    documents of `kind`, or of both kinds without one. A question without a full-text match is
    ranked by its vector alone."""
    nearest = await store.nearest(vector, VECTOR_DEPTH, kind)
    matching = await store.matching(question, FULL_TEXT_DEPTH, kind)
    return [
        KnowledgeResult(
            chunk_id=row.id,
            document_path=row.document_path,
            kind=row.kind,
            title=row.title,
            section_path=row.section_path,
            content=row.content,
        )
        for row in await store.read(fuse(nearest, matching)[:k])
    ]


def fuse(*rankings: Sequence[uuid.UUID]) -> list[uuid.UUID]:
    """Reciprocal Rank Fusion: every chunk of the rankings, each ranking best first, by the sum
    of 1 / (RRF_K + its place) over the rankings that hold it, the places counted from zero. Of
    two chunks with one score, the one met first comes first."""
    scores: dict[uuid.UUID, float] = {}
    for ranking in rankings:
        for place, chunk_id in enumerate(ranking):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (RRF_K + place)
    return sorted(scores, key=lambda chunk_id: scores[chunk_id], reverse=True)
