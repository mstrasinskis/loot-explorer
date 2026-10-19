# ADR-0005: LangChain for search and the assistant

**Status:** Accepted · 2026-09-23 · Updated 2026-10-19

## Context

Search and the assistant need AI features beyond recognition: embeddings, a knowledge base and a tool-calling agent. The draft plan used LangChain for search and LangGraph for the assistant, with an explicit graph, `interrupt` for clarification and a checkpointer for resumable threads.

For the course project the author kept application code off LangGraph's own API, so that the assistant stayed a plain LangChain agent, and a Ruff rule banned the import. The course is over, and on 2026-10-03 the author lifted the ban: `langchain` depends on `langgraph`, `create_agent` compiles a LangGraph graph internally, and a feature that needs a graph may use the package directly.

Recognition is a port of the TypeScript client. Golden fixtures pin its prompt, schema and request body, and it reads the cost that OpenRouter reports. It needs no framework.

## Decision

- **LangChain:** search and the assistant use `langchain`, `langchain-core` and integration packages. The chat model is `ChatOpenRouter` from `langchain-openrouter`, so OpenRouter stays the only AI provider ([ADR-0002](0002-recognition-on-backend.md)).
- **The assistant** is a tool-calling agent built with `create_agent`.
  - A clarifying question is an ordinary conversation turn.
  - The server keeps the conversation, its last ten exchanges, and puts them before each message as the agent's history ([ADR-0024](0024-assistant-conversation-on-the-server.md)).
- **LangGraph is allowed.** It is part of LangChain, and application code may import `langgraph` where a feature needs a graph, an interrupt, a checkpointer or a store. Today nothing does.
- **Recognition** keeps its direct `httpx` client.

## Consequences

- **The conversation state is a table of ours,** not a LangGraph thread: the server replays the last ten exchanges, text only, and a request is one message of at most 4,000 characters ([ADR-0024](0024-assistant-conversation-on-the-server.md)).
- **Durable workflows,** such as resumable runs or human approval steps, are possible with a checkpointer and a store. None is planned, and a feature that needs them designs them anew.
- **Locked dependency:** `uv.lock` pins `langgraph` like any other package. Upgrading `langchain` can change the agent's behavior, and the tests with a scripted fake chat model catch such changes.
- **Separate OpenRouter clients:** recognition uses `httpx`, the assistant `ChatOpenRouter`, and the embeddings a client of our own ([ADR-0012](0012-own-catalog-search-and-embeddings.md)). All read the key from the same backend setting.
- Tracing is not this ADR's concern: [ADR-0015](0015-langsmith-tracing.md) decides it.
