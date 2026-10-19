"""Search the knowledge base with the store's hybrid search, within one kind of document, the
advice on belongings or the help with the app, or over both."""

import uuid
from dataclasses import dataclass

from langchain_core.documents import Document
from langchain_postgres import PGVectorStore

from app.knowledge.chunking import Kind
from app.knowledge.store import hybrid_search_config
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
    store: PGVectorStore,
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
    store: PGVectorStore, question: str, vector: list[float], k: int = 5, kind: Kind | None = None
) -> list[KnowledgeResult]:
    """The `k` chunks that match `question` best, with `vector` as its embedding, among the
    documents of `kind`, or of both kinds without one. The eval embeds each question once for
    all its searches."""
    # A config of its own for each search. asimilarity_search() would write the first question
    # into the store's shared config, and every later search would reuse its full-text query.
    # The filter reaches both of its channels.
    documents = await store.asimilarity_search_by_vector(
        vector,
        k=k,
        filter=kind_filter(kind),
        hybrid_search_config=hybrid_search_config(question),
    )
    return [to_result(document) for document in documents]


def kind_filter(kind: Kind | None) -> dict[str, str] | None:
    """The store's metadata filter for the documents of `kind`, or none for both kinds."""
    return None if kind is None else {"kind": kind}


def to_result(document: Document) -> KnowledgeResult:
    """A chunk that the store returned."""
    return KnowledgeResult(
        chunk_id=uuid.UUID(document.id),
        document_path=document.metadata["document_path"],
        kind=document.metadata["kind"],
        title=document.metadata["title"],
        section_path=document.metadata["section_path"],
        content=document.page_content,
    )
