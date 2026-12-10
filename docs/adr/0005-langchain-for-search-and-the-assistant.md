# ADR-0005: LangChain for search and the assistant

**Status:** Accepted · 2026-09-23 · Updated 2026-12-10

## Context

Search and the assistant need AI features beyond recognition: embeddings, a knowledge base and a tool-calling agent. The draft plan used LangChain for search and LangGraph for the assistant, with an explicit graph, `interrupt` for clarification and a checkpointer for resumable threads.

The assistant is a plain LangChain agent and needs no graph of its own. No rule keeps code off LangGraph's own API: `langchain` depends on `langgraph`, `create_agent` compiles a LangGraph graph internally, and a feature that needs a graph may use the package directly.

Recognition is a port of the TypeScript client. Golden fixtures pin its prompt, schema and request body, and it reads the cost that OpenRouter reports. It needs no framework.

## Decision

- **LangChain:** the assistant uses `langchain`, `langchain-core` and integration packages, and search uses none of them. The chat model is `ChatOpenRouter` from `langchain-openrouter`, so OpenRouter stays the only AI provider ([ADR-0002](0002-recognition-on-backend.md)).
- **The assistant** is a tool-calling agent built with `create_agent`.
  - A clarifying question is an ordinary conversation turn.
  - The server keeps the conversation, its latest exchanges, and puts them before each message as the agent's history, with a summary of the older ones in its prompt ([ADR-0024](0024-assistant-conversation-on-the-server.md)).
- **The knowledge base's store is ours:** `KnowledgeStore`, over `knowledge_chunks` and its FTS5 index in the app's SQLite database, with each chunk's vector as bytes. A search compares the question's vector with every chunk's in numpy, ranks the full text with FTS5 under Porter stemming, and fuses the two rankings by Reciprocal Rank Fusion ([ADR-0033](0033-one-image-with-sqlite.md)). The chunker is ours too: it splits the library at its headings, and a long section between its paragraphs.
- **LangGraph is allowed.** It is part of LangChain, and application code may import `langgraph` where a feature needs a graph, an interrupt, a checkpointer or a store. Today only `app/assistant/tools.py` does, for `get_stream_writer()`.
- **Recognition** keeps its direct `httpx` client.

## Consequences

- **The conversation state is a table of ours,** not a LangGraph thread: the server replays the latest exchanges, text only, with a summary of the older ones, and a request is one message of at most 4,000 characters ([ADR-0024](0024-assistant-conversation-on-the-server.md)).
- **Durable workflows,** such as resumable runs or human approval steps, are possible with a checkpointer and a store. None is planned, and a feature that needs them designs them anew.
- **No vector store of LangChain's, and no vector database:** the knowledge base's ranking is code of ours, with tests of its own, and the constants of the fusion are ours to change.
- **Locked dependency:** `uv.lock` pins `langgraph` like any other package. Upgrading `langchain` can change the agent's behavior, and the tests with a scripted fake chat model catch such changes.
- **Separate OpenRouter clients:** recognition uses `httpx`, the assistant `ChatOpenRouter`, and the embeddings a client of our own ([ADR-0012](0012-own-catalog-search-and-embeddings.md)). All read the key from the same backend setting.
- Tracing is not this ADR's concern: [ADR-0015](0015-langsmith-tracing.md) decides it.
