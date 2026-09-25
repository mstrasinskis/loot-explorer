"""Known models for search. The app refuses to start with a CHAT_MODEL or EMBEDDING_MODEL that
is not listed here."""

from dataclasses import dataclass

DEFAULT_CHAT_MODEL = "openai/gpt-5.6-luna"
DEFAULT_EMBEDDING_MODEL = "voyageai/voyage-4-lite"

# Model ID -> its lowest reasoning effort. Query analysis needs no reasoning.
CHAT_MODELS: dict[str, str] = {
    "openai/gpt-5.6-luna": "none",
}


@dataclass(frozen=True)
class EmbeddingModel:
    # The vector(n) columns have this dimension, so another one needs a migration.
    dimension: int


EMBEDDING_MODELS: dict[str, EmbeddingModel] = {
    "voyageai/voyage-4-lite": EmbeddingModel(dimension=1024),
}
