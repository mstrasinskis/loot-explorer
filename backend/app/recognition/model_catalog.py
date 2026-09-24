"""Known recognition models, ported from the frontend's aiModels.ts.

This is the candidate list for the Stage 2 evaluation. Production uses only the model that
RECOGNITION_MODEL names, and the app refuses to start with a model that is not listed here.
"""

DEFAULT_RECOGNITION_MODEL = "google/gemini-3.5-flash-lite"

# Model ID -> whether the model accepts `temperature`. Requests to the others omit it.
RECOGNITION_MODELS: dict[str, bool] = {
    "openai/gpt-6-luna": False,
    "deepseek/deepseek-v4.1-flash": True,
    "google/gemini-3.8-flash": True,
    "google/gemini-3.7-flash": True,
    "google/gemini-3.5-flash-lite": True,
    "openai/gpt-5.6-luna": False,
    "openai/gpt-5.6-terra": False,
    "openai/gpt-5.6-sol": False,
    "x-ai/grok-4.5": True,
    "google/gemini-3.1-flash-image": True,
    "openai/gpt-5.5": False,
    "anthropic/claude-opus-4.7": False,
    "google/gemma-4-31b-it": True,
    "openai/gpt-5.4-nano": False,
    "openai/gpt-5.4-mini": False,
    "openai/gpt-5.4": False,
    "openai/gpt-5.2-codex": False,
    "openai/gpt-5.2": False,
    "anthropic/claude-haiku-4.5": True,
    "google/gemini-2.5-flash-image": True,
    "openai/gpt-5-mini": False,
    "openai/gpt-5-nano": False,
    "google/gemini-2.5-flash-lite": True,
    "google/gemini-2.5-flash": True,
    "openai/gpt-4.1-mini": True,
    "openai/gpt-4.1-nano": True,
    "openai/gpt-4o-2024-11-20": True,
    "openai/gpt-4o-mini": True,
    "openai/gpt-4o": True,
}


def supports_temperature(model: str) -> bool:
    return RECOGNITION_MODELS[model]
