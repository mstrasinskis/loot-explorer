"""The embeddings for search: a client of OpenRouter's /embeddings."""

from collections.abc import Sequence
from typing import Annotated, Literal

import httpx
from fastapi import Depends, Request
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


class OpenRouterEmbeddings:
    """EMBEDDING_MODEL through OpenRouter, on the app's HTTP client."""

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


def get_embeddings(request: Request) -> OpenRouterEmbeddings:
    """The client that the lifespan in `app/main.py` built."""
    return request.app.state.embeddings


EmbeddingsDep = Annotated[OpenRouterEmbeddings, Depends(get_embeddings)]
