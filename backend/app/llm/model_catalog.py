"""Known models for search. The app refuses to start with a CHAT_MODEL or EMBEDDING_MODEL that
is not listed here."""

from dataclasses import dataclass

DEFAULT_CHAT_MODEL = "openai/gpt-5.6-luna"
DEFAULT_EMBEDDING_MODEL = "voyageai/voyage-4-lite"

# Model ID -> its lowest reasoning effort, which build_chat_model() sets. The Gemini models are
# the other candidates of D6 in docs/backlog.md, which the Stage 5 real-model checks compare.
CHAT_MODELS: dict[str, str] = {
    "openai/gpt-5.6-luna": "none",
    "google/gemini-3.7-flash": "low",
    "google/gemini-3.8-flash": "low",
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
    # The search eval calibrated the threshold on 2026-09-25 for template version 1, as the
    # Duplicate check section of docs/architecture.md records. Version 2 took it over on
    # 2026-09-27 without a new calibration, which docs/backlog.md lists.
    "voyageai/voyage-4-lite": EmbeddingModel(
        dimension=1024, duplicate_threshold=0.85, duplicate_template_version=2
    ),
}
