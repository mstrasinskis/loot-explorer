# Stage 4 — Natural-language search (LangChain)

**Status:** Proposal · **Depends on:** Stage 3a; D0, D4 in the [roadmap](../roadmap.md) · **Decisions:** [ADR-0005](../adr/0005-langchain-without-langgraph.md)

## Goal

Answer queries such as "Show me my trousers" or "Find something similar to these pants" from the user's catalog. The app has no search UI today, because the PRD's "search by description" was never built, so this stage adds both the backend and the UI.

## Scope

1. **Evaluation set first.**
   - Use the Stage 3a seed catalog plus about 30 queries with their expected item IDs.
   - Split the queries into two classes and score them separately:
     - exact listing and filter queries ("all my blue clothing")
     - similarity queries ("something like this jacket")
   - Include every language chosen in D4.
2. **Embedding text:**
   - Fill a versioned template with name, description, longDescription, category label, tags, color and material.
   - Store the template version and a hash of the text with each embedding, so stale entries can be detected.
3. **Index lifecycle:**
   - Embed when an item is created, or updated in a field the template uses.
   - Delete the embedding when the item is deleted.
   - A backfill CLI re-embeds everything.
   - Every index entry carries the account ID, and every search filters by it.
   - The vector store is chosen at the start of the stage (for example sqlite-vec next to the SQLite catalog, Chroma, or pgvector) and recorded in an ADR.
4. **Retrieval with LangChain:**
   - Parse structured filters (category, color, material, container) with the chat model's `with_structured_output`. The target is a Pydantic model whose allowed values come from the domain lists.
   - Apply the filters exactly, then rank semantically within the filtered set.
   - Item-to-item similarity uses the stored embedding of the reference item.
   - Embeddings and the vector store sit behind LangChain's `Embeddings` and `VectorStore` interfaces. The Stage 5 assistant reuses the resulting retriever as a tool.
5. **Grounded answers (optional):** a generated answer may cite only retrieved items and must link to them by ID.
6. **LangChain setup** ([ADR-0005](../adr/0005-langchain-without-langgraph.md)):
   - **Chat model:** `ChatOpenRouter` from `langchain-openrouter`, set by one backend setting (`CHAT_MODEL`). As with recognition, no request can choose a model.
   - **Embeddings:** `langchain-openrouter` 0.2.9 provides only a chat model. If D4 picks OpenRouter embeddings, first try `OpenAIEmbeddings` from `langchain-openai` against OpenRouter's endpoint. If that does not work, write a small `Embeddings` class.
   - **Usage:** record tokens and cost for every model call. `ChatOpenRouter` puts OpenRouter's reported cost in `response_metadata["cost"]`.
   - **Guardrails:**
     - A Ruff `banned-api` rule forbids importing `langgraph`. Add it together with the first LangChain dependency.
     - LangSmith tracing stays off.
   - **Tests:** unit tests stay offline, using `DeterministicFakeEmbedding` and a fake chat model from `langchain-core`. Only the eval calls real models.
7. **API and UI:**
   - `GET /api/search?q=…` returns item IDs with scores, and the optional answer.
   - A search bar on `/inventory`. Results open the item cards.
8. **Course check (D0):** confirm which LangChain components must be demonstrated before settling the implementation details.

## Acceptance criteria

- The agreed queries return relevant items from the correct catalog, with metrics reported per query class (for example recall@5 and MRR).
- Items that were edited or deleted do not produce stale results, and a test covers this.
- The evaluation records expected matches, missed items and irrelevant results.
- The feature can be demonstrated from `backend/` with seed data alone.
