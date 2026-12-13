# AGENTS.md — backend/app/llm

The code map of `app/llm/`. [backend/AGENTS.md](../../AGENTS.md) holds the backend's commands and rules, and this file never repeats them.

## Code map

- `openrouter.py`: what every OpenRouter call shares: `post()`, `read_usage()`, `completion_text()` and `json_text()`. `completion_text()` raises an `ApiError` for a refused or filtered answer, and for one cut off at `max_tokens`. `upstream_error()` makes a refused response `out_of_credit`, for OpenRouter's 402 or its 403 that names a spent limit in `metadata.limit_source`, or else `provider_error`, and `upstream_error_message()` redacts the key from OpenRouter's message.
- `chat.py`: `ChatModel`, a model built for one use with its OpenRouter ID, which picks the tuning and names the model in the usage. `build_chat_model()` gives the SDK a no-op debug logger, because with `OPENROUTER_DEBUG` set it would log each request's headers, the key included. The chat modes ([ADR-0038](../../../docs/adr/0038-quick-and-thorough-chats.md)): `chat_model_ids()` lists the models that the lifespan builds, and `account_model()` gives the account's, or 503 `not_configured` without a key.
- `tuning.py`: the tunings by model ([ADR-0037](../../../docs/adr/0037-tunings-by-model.md)). `tuned_for()` gives a model's own tuning, by its exact ID, or else the prompt of `DEFAULT_CHAT_MODEL` with no effort, and `reasoning_field()` the request's `reasoning`, none for a model at its own effort.
- `embeddings.py`: `OpenRouterEmbeddings`, a client of our own, whose `embed()` returns the vectors with what the request billed.
- `tracing.py`: `build_tracing()` and `TracingDep` ([ADR-0015](../../../docs/adr/0015-langsmith-tracing.md)).
