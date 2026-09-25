"""Search the knowledge base with the store's hybrid search."""

import uuid
from dataclasses import dataclass

from langchain_postgres import PGVectorStore

from app.knowledge.store import hybrid_search_config
from app.llm.embeddings import OpenRouterEmbeddings
from app.schemas import Usage


@dataclass(frozen=True)
class KnowledgeResult:
    """A chunk found for a question, with what an answer needs to cite it."""

    chunk_id: uuid.UUID
    document_path: str
    title: str
    section_path: str
    # The title, the section path and the tags, then the chunk's text
    content: str


async def search_knowledge(
    store: PGVectorStore, embeddings: OpenRouterEmbeddings, question: str, k: int = 5
) -> tuple[list[KnowledgeResult], Usage | None]:
    """The `k` chunks that match `question` best, best first, and what its embedding billed,
    which the caller records for its account.

    Raises ApiError when the embedding fails, with the usage of a billed failure.
    """
    vectors, usage = await embeddings.embed([question], input_type="query")
    # A config of its own for each search. asimilarity_search() would write the first question
    # into the store's shared config, and every later search would reuse its full-text query.
    documents = await store.asimilarity_search_by_vector(
        vectors[0], k=k, hybrid_search_config=hybrid_search_config(question)
    )
    results = [
        KnowledgeResult(
            chunk_id=uuid.UUID(document.id),
            document_path=document.metadata["document_path"],
            title=document.metadata["title"],
            section_path=document.metadata["section_path"],
            content=document.page_content,
        )
        for document in documents
    ]
    return results, usage
