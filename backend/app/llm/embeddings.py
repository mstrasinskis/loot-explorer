"""The embeddings for search: a LangChain Embeddings class over OpenRouter's /embeddings."""

from collections.abc import Sequence
from typing import Annotated, Literal

import httpx
from fastapi import Depends, Request
from langchain_core.embeddings import Embeddings
from pydantic import BaseModel, FiniteFloat, TypeAdapter, ValidationError

from app.config import Settings
from app.errors import ApiError
from app.llm.openrouter import post, read_usage
from app.models import EMBEDDING_DIMENSION
from app.schemas import Usage

EMBEDDING_TIMEOUT_SECONDS = 15
MAX_TEXTS_PER_REQUEST = 100

InputType = Literal["query", "document"]


class _Embedding(BaseModel):
    index: int
    # NaN and infinity are no coordinates: a search could compare nothing with them.
    embedding: list[FiniteFloat]


_EMBEDDINGS = TypeAdapter(list[_Embedding])


class OpenRouterEmbeddings(Embeddings):
    """EMBEDDING_MODEL through OpenRouter, on the app's HTTP client.

    LangChain's methods drop the usage, so a caller that records it uses `embed()`.
    """

    def __init__(self, http_client: httpx.AsyncClient, settings: Settings) -> None:
        self._http_client = http_client
        self._settings = settings
        self.model = settings.embedding_model

    async def embed(
        self, texts: Sequence[str], *, input_type: InputType
    ) -> tuple[list[list[float]], Usage | None]:
        """Embed 1 to MAX_TEXTS_PER_REQUEST texts in one request, with what it billed.

        Raises ApiError.
        """
        if not 1 <= len(texts) <= MAX_TEXTS_PER_REQUEST:
            raise ValueError(f"embed() takes 1 to {MAX_TEXTS_PER_REQUEST} texts, not {len(texts)}")
        payload = await post(
            self._http_client,
            self._settings,
            "embeddings",
            {"model": self.model, "input": list(texts), "input_type": input_type},
            timeout=EMBEDDING_TIMEOUT_SECONDS,
        )
        usage = read_usage(payload, self.model)
        try:
            embeddings = sorted(
                _EMBEDDINGS.validate_python(payload.get("data")), key=lambda e: e.index
            )
        except ValidationError as error:
            raise ApiError(
                "provider_error", "OpenRouter returned unreadable embeddings.", usage
            ) from error
        if len(embeddings) != len(texts):
            raise ApiError(
                "provider_error",
                f"OpenRouter returned {len(embeddings)} embeddings for {len(texts)} texts.",
                usage,
            )
        if [embedding.index for embedding in embeddings] != list(range(len(texts))):
            raise ApiError("provider_error", "OpenRouter returned unexpected indexes.", usage)
        sizes = (len(embedding.embedding) for embedding in embeddings)
        wrong = next((size for size in sizes if size != EMBEDDING_DIMENSION), None)
        if wrong is not None:
            raise ApiError(
                "provider_error",
                f"OpenRouter returned an embedding of {wrong} dimensions, not {EMBEDDING_DIMENSION}.",
                usage,
            )
        return [embedding.embedding for embedding in embeddings], usage

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), MAX_TEXTS_PER_REQUEST):
            batch = texts[start : start + MAX_TEXTS_PER_REQUEST]
            batch_vectors, _ = await self.embed(batch, input_type="document")
            vectors.extend(batch_vectors)
        return vectors

    async def aembed_query(self, text: str) -> list[float]:
        vectors, _ = await self.embed([text], input_type="query")
        return vectors[0]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError("The app is async. Use aembed_documents().")

    def embed_query(self, text: str) -> list[float]:
        raise NotImplementedError("The app is async. Use aembed_query().")


def get_embeddings(request: Request) -> OpenRouterEmbeddings:
    """The client that the lifespan in `app/main.py` built."""
    return request.app.state.embeddings


EmbeddingsDep = Annotated[OpenRouterEmbeddings, Depends(get_embeddings)]
