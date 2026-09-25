"""Known models for search. The app refuses to start with a CHAT_MODEL that is not listed here."""

DEFAULT_CHAT_MODEL = "openai/gpt-5.6-luna"

# Model ID -> its lowest reasoning effort. Query analysis needs no reasoning.
CHAT_MODELS: dict[str, str] = {
    "openai/gpt-5.6-luna": "none",
}
