# Stage 4 — Natural-language search and duplicate check (LangChain)

**Status:** Proposal · **Depends on:** Stage 3a; D0, D4 in the [roadmap](../roadmap.md) · **Decisions:** [ADR-0005](../adr/0005-langchain-without-langgraph.md), [ADR-0007](../adr/0007-postgres-pgvector.md)

## Goal

Answer queries such as "Show me my trousers" or "Find something similar to these pants" from the user's catalog. The app has no search UI today, because the PRD's "search by description" was never built, so this stage adds both the backend and the UI.

The stage also moves the capture screen's duplicate check onto the same embeddings. The current word-overlap check is unreliable.

## Scope

1. **Evaluation set first.**
   - Use the Stage 3a seed catalog plus about 30 queries with their expected item IDs.
   - Split the queries into two classes and score them separately:
     - exact listing and filter queries ("all my blue clothing")
     - similarity queries ("something like this jacket")
   - Add labeled pairs for the duplicate check (item 5):
     - the same item as two separate captures describe it, for example recognition output from two photos of it
     - near misses, such as two different black T-shirts
   - Include every language chosen in D4.
2. **Embedding text:**
   - Fill a versioned template with name, description, longDescription, category label, tags, color and material.
   - Store the template version and a hash of the text with each embedding, so stale entries can be detected.
3. **Index lifecycle:**
   - Embed when an item is created, or updated in a field the template uses.
   - Deleting an item deletes its embedding, through the foreign key.
   - A backfill CLI re-embeds missing and stale entries, or everything on request.
   - Every index entry carries the account ID, and every search filters by it.
   - **Storage** ([ADR-0007](../adr/0007-postgres-pgvector.md)): a Postgres table with a pgvector column, next to `items`.
     - This stage's migration runs `CREATE EXTENSION IF NOT EXISTS vector` and creates the table. The column is `vector(n)`, with n from the D4 model.
     - Search is exact, with no approximate index, until measurements say otherwise. An HNSW index would need iterative scans, because pgvector applies filters after the index scan.
4. **Retrieval with LangChain:**
   - Parse structured filters (category, color, material, container) with the chat model's `with_structured_output`. The target is a Pydantic model whose allowed values come from the domain lists.
   - Apply the filters exactly, then rank semantically within the filtered set.
   - Item-to-item similarity uses the stored embedding of the reference item.
   - Embeddings and the vector store sit behind LangChain's `Embeddings` and `VectorStore` interfaces. The Stage 5 assistant reuses the resulting retriever as a tool.
   - The vector store is `PGVectorStore` from `langchain-postgres`, over the Alembic-managed table and the app's `AsyncEngine`.
     - It commits on its own connection, so an item is saved first and embedded afterwards. A failed embedding call leaves a gap that the backfill CLI fills.
     - If the package gets in the way, replace it with a small `VectorStore` over the same table. It is at version 0.0.x, and it pins the Python `pgvector` package below 0.4.
5. **Duplicate check at capture:**
   - **Today:** the capture review compares each recognized item with every stored item, in the browser, using `calculateItemSameness()` in `src/utils/itemSameness.ts`.
     - The score is a weighted word overlap on name, tags and description, plus comparisons of material, size and weight. The threshold is fixed at 0.65.
     - It misses paraphrases, synonyms and other languages, and it needs the whole catalog in the browser.
   - **Replacement:** the backend embeds each recognized item with the item 2 template and searches the account's catalog.
     - Items with cosine similarity at or above `DUPLICATE_SIMILARITY_THRESHOLD` come back as candidates, at most three per item.
     - The threshold is a backend setting. No request can change it.
   - **Calibration:** choose the threshold from the eval's duplicate pairs, never by guessing.
     - Report precision and recall at several thresholds.
     - Record the chosen threshold with the embedding model and template version. A new model or template means recalibrating.
   - **Warning only:** embeddings measure how alike two descriptions are, not whether two photos show the same object.
     - Two identical black T-shirts look like duplicates, so the UI warns and the user decides.
     - Nothing is merged or blocked automatically.
6. **Grounded answers (optional):** a generated answer may cite only retrieved items and must link to them by ID.
7. **LangChain setup** ([ADR-0005](../adr/0005-langchain-without-langgraph.md)):
   - **Chat model:** `ChatOpenRouter` from `langchain-openrouter`, set by one backend setting (`CHAT_MODEL`). As with recognition, no request can choose a model.
   - **Embeddings:** `langchain-openrouter` 0.2.9 provides only a chat model. If D4 picks OpenRouter embeddings, first try `OpenAIEmbeddings` from `langchain-openai` against OpenRouter's endpoint. If that does not work, write a small `Embeddings` class.
   - **Usage:** record tokens and cost for every model call. `ChatOpenRouter` puts OpenRouter's reported cost in `response_metadata["cost"]`.
   - **Guardrails:**
     - A Ruff `banned-api` rule forbids importing `langgraph`. Add it together with the first LangChain dependency.
     - LangSmith tracing stays off.
   - **Tests:** unit tests stay offline, using `DeterministicFakeEmbedding` and a fake chat model from `langchain-core`. Vector search tests run against the Postgres test container. Only the eval calls real models.
8. **API and UI:**
   - `GET /api/search?q=…` returns item IDs with scores, and the optional answer.
   - `POST /api/items/duplicates` takes the unsaved items from the capture review and returns candidate item IDs with their similarity.
   - A search bar on `/inventory`. Results open the item cards.
   - The capture review keeps its "Similar Items Detected" warning, now fed by the API.
     - It asks again, debounced, when the user edits a field the template uses.
     - Delete `src/utils/itemSameness.ts`. Its `findSimilarItemGroups()` has no callers today.
9. **Course check (D0):** confirm which LangChain components must be demonstrated before settling the implementation details.

## Acceptance criteria

- The agreed queries return relevant items from the correct catalog, with metrics reported per query class (for example recall@5 and MRR).
- Items that were edited or deleted do not produce stale results, and a test covers this.
- The evaluation records expected matches, missed items and irrelevant results.
- The duplicate check reports precision and recall on the labeled pairs at the chosen threshold. The threshold is recorded with the embedding model and template version.
- The capture review no longer uses the word-overlap check.
- The feature can be demonstrated from `backend/` with seed data alone.
