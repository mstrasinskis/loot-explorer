"""The embeddings for search: a LangChain Embeddings class over OpenRouter's /embeddings."""

import asyncio
import math
from collections.abc import Sequence
from typing import Literal

import httpx
from langchain_core.embeddings import Embeddings
from pydantic import BaseModel, FiniteFloat, TypeAdapter, ValidationError

from app.config import Settings
from app.errors import ApiError
from app.llm.model_catalog import EMBEDDING_MODELS
from app.recognition.service import APP_TITLE, round_cents, upstream_error_message
from app.schemas import Usage

EMBEDDING_TIMEOUT_SECONDS = 15
MAX_TEXTS_PER_REQUEST = 100

InputType = Literal["query", "document"]


class _Embedding(BaseModel):
    index: int
    # pgvector rejects NaN and infinity.
    embedding: list[FiniteFloat]


class _Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int = 0
    total_tokens: int
    cost: float | None = None


_EMBEDDINGS = TypeAdapter(list[_Embedding])


class OpenRouterEmbeddings(Embeddings):
    """EMBEDDING_MODEL through OpenRouter, on the app's HTTP client.

    LangChain's methods drop the usage, so a caller that records it uses `embed()`.
    """

    def __init__(self, http_client: httpx.AsyncClient, settings: Settings) -> None:
        self._http_client = http_client
        self._settings = settings
        self.model = settings.embedding_model
        self.dimension = EMBEDDING_MODELS[self.model].dimension

    async def embed(
        self, texts: Sequence[str], *, input_type: InputType
    ) -> tuple[list[list[float]], Usage | None]:
        """Embed 1 to MAX_TEXTS_PER_REQUEST texts in one request, with what it billed.

        Raises ApiError.
        """
        if not 1 <= len(texts) <= MAX_TEXTS_PER_REQUEST:
            raise ValueError(f"embed() takes 1 to {MAX_TEXTS_PER_REQUEST} texts, not {len(texts)}")
        settings = self._settings
        secret = settings.openrouter_api_key
        api_key = secret.get_secret_value() if secret else ""
        if not api_key:
            raise ApiError("not_configured", "OPENROUTER_API_KEY is not set.")

        timeout = EMBEDDING_TIMEOUT_SECONDS
        try:
            # httpx applies its timeout to each phase, and this one bounds the whole call.
            async with asyncio.timeout(timeout):
                response = await self._http_client.post(
                    f"{settings.openrouter_base_url.rstrip('/')}/embeddings",
                    json={"model": self.model, "input": list(texts), "input_type": input_type},
                    headers={
                        "accept": "application/json",
                        "authorization": f"Bearer {api_key}",
                        "x-openrouter-title": APP_TITLE,
                    },
                    timeout=timeout,
                )
        except (TimeoutError, httpx.TimeoutException) as error:
            raise ApiError(
                "provider_timeout", f"OpenRouter did not answer within {timeout:g} seconds."
            ) from error
        except httpx.HTTPError as error:
            raise ApiError(
                "provider_error", f"Could not reach OpenRouter ({type(error).__name__})."
            ) from error

        if not response.is_success:
            raise ApiError("provider_error", upstream_error_message(response, api_key))
        try:
            payload = response.json()
        except ValueError as error:
            raise ApiError("provider_error", "OpenRouter returned unreadable JSON.") from error
        if not isinstance(payload, dict):
            raise ApiError("provider_error", "OpenRouter returned an unexpected response.")
        usage = self._read_usage(payload.get("usage"))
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
        wrong = next((size for size in sizes if size != self.dimension), None)
        if wrong is not None:
            raise ApiError(
                "provider_error",
                f"OpenRouter returned an embedding of {wrong} dimensions, not {self.dimension}.",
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

    def _read_usage(self, value: object) -> Usage | None:
        try:
            usage = _Usage.model_validate(value)
        except ValidationError:
            return None
        cost = usage.cost if usage.cost is not None and math.isfinite(usage.cost) else 0.0
        return Usage(
            model=self.model,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            total_tokens=usage.total_tokens,
            cost_cents=round_cents(cost),
        )
