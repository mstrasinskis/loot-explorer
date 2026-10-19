"""The knowledge-base store: langchain-postgres's PGVectorStore over knowledge_chunks."""

from typing import Annotated

from fastapi import Depends, Request
from langchain_core.embeddings import Embeddings
from langchain_postgres import PGEngine, PGVectorStore
from langchain_postgres.v2.hybrid_search_config import HybridSearchConfig, reciprocal_rank_fusion
from sqlalchemy.ext.asyncio import AsyncEngine

from app.models import KnowledgeChunk

# Kept by the search eval, as docs/architecture.md records under "Store and search".
RRF_K = 60
FULL_TEXT_DEPTH = 20
VECTOR_DEPTH = 20


def hybrid_search_config(fts_query: str = "") -> HybridSearchConfig:
    """The store's hybrid search: the vector and full-text channels, fused by Reciprocal Rank
    Fusion. The full-text side matches `fts_query` with plainto_tsquery(), so a chunk must
    contain every word of it."""
    return HybridSearchConfig(
        tsv_column="content_tsv",
        tsv_lang="english",
        fts_query=fts_query,
        fusion_function=reciprocal_rank_fusion,
        fusion_function_parameters={"rrf_k": RRF_K},
        primary_top_k=VECTOR_DEPTH,
        secondary_top_k=FULL_TEXT_DEPTH,
    )


async def open_store(engine: AsyncEngine, embeddings: Embeddings) -> PGVectorStore:
    """The store on the app's engine, so that it shares the app's connection pool.

    Each of its writes commits on a connection of its own.
    """
    return await PGVectorStore.create(
        PGEngine.from_engine(engine),
        embeddings,
        KnowledgeChunk.__tablename__,
        id_column="id",
        metadata_columns=["document_path", "kind", "title", "section_path", "chunker_version"],
        metadata_json_column=None,
        hybrid_search_config=hybrid_search_config(),
    )


async def get_knowledge_store(request: Request) -> PGVectorStore:
    """The store on the app's engine, opened by the first request that needs it and kept on the
    app's state, because opening one queries the table's columns. The tests override it."""
    state = request.app.state
    if state.knowledge_store is None:
        state.knowledge_store = await open_store(state.engine, state.embeddings)
    return state.knowledge_store


KnowledgeStoreDep = Annotated[PGVectorStore, Depends(get_knowledge_store)]
