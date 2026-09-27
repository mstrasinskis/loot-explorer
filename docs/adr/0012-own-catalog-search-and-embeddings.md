# ADR-0012: Our own catalog search query and embeddings client

**Status:** Accepted · 2026-09-25

This ADR supersedes one point of [ADR-0007](0007-postgres-pgvector.md): the item embeddings are not searched through a LangChain vector store. The rest of ADR-0007 stands, including `PGVectorStore` for the knowledge base. This ADR also adds a third OpenRouter client to the two that [ADR-0005](0005-langchain-without-langgraph.md) lists.

## Context

ADR-0007 made `PGVectorStore` from `langchain-postgres` the vector store for the item embeddings. If the package got in the way, a small `VectorStore` of our own over the same table would replace it. Planning [Stage 4](../plans/stage-4-search.md) showed that neither fits the catalog search:

- `PGVectorStore` filters only on columns of its own table, and fuses the vector search with a single full-text column. The catalog search filters on columns of `items`, such as the category, the color and the container. It also ranks by name similarity, and it can search from a stored item's embedding.
- Copying those columns into the embeddings table would mean writing that table on every save, even when the embedded text stays the same.
- A `VectorStore` searches by a string or a vector. The catalog search takes a structured query, `CatalogQuery`, which would have to travel in extra arguments. A subclass must also implement methods that nothing would call, such as `from_texts()`.
- The search route, the Stage 5 tool and the eval call the catalog search. None of them needs the `VectorStore` interface.

The embeddings also need a client. `langchain-openrouter` 0.2.9 has only a chat model. `OpenAIEmbeddings` from `langchain-openai` can call OpenRouter's embeddings endpoint, but it drops the usage and cost that OpenRouter reports, and the usage records need both. It would also add `langchain-openai` and the `openai` SDK.

## Decision

- **The catalog search is one function,** `search_catalog()`, over SQLAlchemy Core. One SQL query combines the account filter, the other filters and the ranking of each channel.
- **Our own code writes the item embeddings:** a background task after each save, and a backfill command. They stay in their own table, one row per item, with `ON DELETE CASCADE`, as ADR-0007 decided.
- **The knowledge base keeps `PGVectorStore`,** over our own Alembic-managed table and on the app's `AsyncEngine`, as ADR-0007 decided. Its table holds only chunks, so the store's own filters and fusion are enough.
- **Embeddings come from our own client,** `OpenRouterEmbeddings`, a LangChain `Embeddings` class over `httpx`. It returns the usage and cost with the vectors. OpenRouter stays the only AI provider ([ADR-0002](0002-recognition-on-backend.md)).

## Consequences

- Search still uses LangChain ([ADR-0005](0005-langchain-without-langgraph.md)): `ChatOpenRouter` for the query analysis, the `Embeddings` interface, and `PGVectorStore` and the text splitters for the knowledge base.
  - *(On 2026-09-27, the query analysis left the search, and with it the filters, the name channel and the reference item ([Stage 4](../plans/stage-4-search.md), section 4.4). `ChatOpenRouter` stays for the Stage 5 assistant. The catalog search stays our own function: the items and their embeddings live in the catalog's tables, which `PGVectorStore` cannot search, and the Stage 5 `list_catalog` tool filters on the items' columns. Later that day, the full-text channel and the fusion left too, so the function is one vector query, filtered by the account.)*
- The catalog search's SQL is ours to maintain. Its tests cover each channel on its own.
- An item's embedding is still written in its own transaction, after the item commits, because the embedding call goes to an external API.
- The backend has three OpenRouter clients: recognition's `httpx` client, `ChatOpenRouter` and the embeddings client. All three read the same key.
