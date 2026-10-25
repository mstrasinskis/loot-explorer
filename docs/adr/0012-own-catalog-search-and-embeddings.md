# ADR-0012: Our own catalog search query and embeddings client

**Status:** Accepted · 2026-09-25 · Updated 2026-10-25

This ADR settles how the item embeddings are searched and written, a point that [ADR-0007](0007-postgres-pgvector.md) had left to `PGVectorStore`, and adds a third OpenRouter client to the two of [ADR-0005](0005-langchain-for-search-and-the-assistant.md).

## Context

ADR-0007 made `PGVectorStore` from `langchain-postgres` the vector store for the item embeddings, with a small `VectorStore` of our own over the same table as the fallback. Neither fits the catalog search:

- `PGVectorStore` searches a table of its own shape, and fuses the vector search with a single full-text column. The items and their embeddings live in the catalog's tables, and the assistant's `list_catalog` tool filters on the items' columns.
- Copying the items' columns into the embeddings table would mean writing that table on every save, even when the embedded text stays the same.
- A `VectorStore` searches by a string or a vector, and a subclass must implement methods that nothing would call, such as `from_texts()`. The assistant's tools call the catalog search, and none of them needs the `VectorStore` interface.

The embeddings also need a client. `langchain-openrouter` 0.2.9 has only a chat model. `OpenAIEmbeddings` from `langchain-openai` can call OpenRouter's embeddings endpoint, but it drops the usage and cost that OpenRouter reports, and the usage records need both. It would also add `langchain-openai` and the `openai` SDK.

## Decision

- **The catalog search is one function,** `search_catalog()`: it reads the account's sealed item embeddings, opens them, and ranks them in numpy by their distance to a query's embedding, at most ten ([ADR-0028](0028-encryption-at-rest.md)).
- **Our own code writes the item embeddings:** a background task after each save, and a backfill command. They are sealed in the item's row, so the item's deletion takes them ([ADR-0028](0028-encryption-at-rest.md)).
- **The knowledge base keeps `PGVectorStore`,** over our own Alembic-managed table and on the app's `AsyncEngine`, as ADR-0007 decided. Its table holds only chunks, so the store's own filters and fusion are enough.
- **Embeddings come from our own client,** `OpenRouterEmbeddings`, a LangChain `Embeddings` class over `httpx`. It returns the usage and cost with the vectors. OpenRouter stays the only AI provider ([ADR-0002](0002-recognition-on-backend.md)).

## Consequences

- Search still uses LangChain ([ADR-0005](0005-langchain-for-search-and-the-assistant.md)): the `Embeddings` interface, and `PGVectorStore` and the text splitters for the knowledge base. `ChatOpenRouter` serves the assistant.
- The catalog search is ours to maintain. Its tests cover the ranking, the limit and the isolation between accounts.
- An item's embedding is still written in its own transaction, after the item commits, because the embedding call goes to an external API.
- The backend has three OpenRouter clients: recognition's `httpx` client, `ChatOpenRouter` and the embeddings client. All three read the same key.
- Whether the own embeddings client is still worth it, now that LangSmith traces the assistant's runs, is a question in the [backlog](../backlog.md#the-own-embeddings-client).
