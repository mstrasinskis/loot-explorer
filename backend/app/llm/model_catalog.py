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
    # The cosine similarity from which the duplicate check reports a stored item. The eval
    # calibrates it for one template version, so a template change needs a new calibration.
    duplicate_threshold: float
    duplicate_template_version: int


EMBEDDING_MODELS: dict[str, EmbeddingModel] = {
    # The threshold is a placeholder until the eval calibrates it in step 12 of Stage 4.
    "voyageai/voyage-4-lite": EmbeddingModel(
        dimension=1024, duplicate_threshold=0.8, duplicate_template_version=1
    ),
}
