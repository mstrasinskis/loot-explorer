# Stage 4 — Hybrid search, knowledge base and duplicate check (LangChain)

**Status:** Proposal · **Depends on:** Stage 3a · **Decisions:** [ADR-0005](../adr/0005-langchain-without-langgraph.md), [ADR-0007](../adr/0007-postgres-pgvector.md) · **Course:** [course.md](../course.md)

## Goal

Answer queries such as "Where is my Kindle?", "Show me my trousers" or "Find something similar to these pants" from the user's catalog. The search is hybrid: it analyzes the query first, then searches by name, text, metadata and meaning. The app has no search UI today, because the PRD's "search by description" was never built, so this stage adds both the backend and the UI.

The stage also builds a knowledge base: a library of advice on belongings, written for this repository, chunked and searchable. The Stage 5 assistant uses both searches.

Finally, the stage moves the capture screen's duplicate check onto the item embeddings. The current word-overlap check is unreliable.

## Scope

1. **Evaluation set first.**
   - Use the Stage 3a seed catalog plus about 30 queries with their expected item IDs.
   - Split the queries into classes and score each class separately:
     - name queries, including partial names and typos ("my kindle")
     - listing and filter queries ("all my blue clothing")
     - descriptive queries ("something warm for rainy days")
     - similarity queries ("something like this jacket")
   - Score full-text only, vector only and hybrid side by side, so that each part of the hybrid search has to earn its place.
   - Add about 20 knowledge-base questions with their expected document sections (item 5).
   - Add labeled pairs for the duplicate check (item 6):
     - the same item as two separate captures describe it, for example recognition output from two photos of it
     - near misses, such as two different black T-shirts
   - Queries and documents are in English only, like the UI. Multi-language support is in the [backlog](../backlog.md).
2. **Embedding text:**
   - Fill a versioned template with name, description, longDescription, category label, tags, color and material.
   - Store the template version and a hash of the text with each embedding, so stale entries can be detected.
3. **Index lifecycle:**
   - Embed when an item is created, or updated in a field the template uses.
   - Deleting an item deletes its embedding, through the foreign key.
   - A backfill CLI re-embeds missing and stale entries, or everything on request.
   - Every index entry carries the account ID, and every search filters by it.
   - **Storage** ([ADR-0007](../adr/0007-postgres-pgvector.md)): a Postgres table with a pgvector column, next to `items`.
     - This stage's migration runs `CREATE EXTENSION IF NOT EXISTS` for `vector` and `pg_trgm`, and creates the table. The column is `vector(n)`, with n from the embedding model (item 7).
     - Search is exact, with no approximate index, until measurements say otherwise. An HNSW index would need iterative scans, because pgvector applies filters after the index scan.
4. **Hybrid catalog search:**
   - **Query analysis** comes first. A Pydantic model, `CatalogQuery`, describes a search:
     - names: specific item names, brands or models that the query mentions
     - filters: category and color, with allowed values from the domain lists, and a container, given by name
     - text: the descriptive rest of the query
     - a reference item ID, for "something like this"

     The search bar fills it with the chat model's `with_structured_output`. In Stage 5 the agent fills it as the arguments of `search_catalog`, so a chat turn needs no extra model call. If the analysis fails, the search runs on the raw query without filters instead of failing.
   - **Channels:**
     - **Metadata:** the filters become exact SQL conditions that narrow every other channel. A container name resolves to an item through the name channel. Material is free text in the item model, so it goes through the text channels.
     - **Name:** trigram similarity (`pg_trgm`) between the query's names and item names. It tolerates typos and partial names.
     - **Full text:** Postgres full-text search over a weighted `tsvector` of the item's text fields, with the name weighted highest. The `tsvector` is a generated column with a GIN index, so it never goes stale.
     - **Vector:** cosine similarity with the item embeddings. For a reference item, its stored embedding is the query.
   - **Ranking:**
     - Name matches above a threshold come first.
     - Reciprocal Rank Fusion orders the rest from the full-text and vector rankings.
     - A query with filters only, such as "all my blue clothing", lists every matching item.
     - The eval sets the threshold and the fusion parameters.
   - **Implementation:**
     - `PGVectorStore`'s hybrid mode fuses one full-text column with the vector search, and it filters only on columns of its own table.
     - The catalog needs filters on `items` and a name channel. It therefore uses the fallback that [ADR-0007](../adr/0007-postgres-pgvector.md) allows: a small `VectorStore` over our own tables, with the hybrid query in SQL.
     - The Stage 5 assistant reuses the resulting retriever as a tool.
5. **Knowledge base:**
   - **Library:** Markdown documents in `backend/knowledge/`, committed with the code.
     - Topics: care and cleaning by material, footwear, storage and pests, electronics and batteries, simple repairs, care labels, decluttering, the cost of ownership and packing.
     - Start with about 30 documents, each with several sections, so that chunking matters.
     - Each document starts with front matter: a title, and tags such as the materials it covers.
     - The documents are generated with a model for this repository. The author reviews each one before it is committed, because wrong care advice can damage belongings. Nothing is copied from websites, manuals or books.
   - **Chunking** (`langchain-text-splitters`):
     - `MarkdownHeaderTextSplitter` splits on headers and keeps the header path. `RecursiveCharacterTextSplitter` splits long sections further, with overlap.
     - Each chunk's embedded text starts with the document title, the section path and the tags.
     - The eval compares at least two chunk sizes and overlaps. The chosen setting is recorded as a chunker version.
   - **Storage and ingestion:**
     - A chunk table, shared by all accounts, holds the vector, a full-text column, the document path, title and section path, the chunker version and a text hash.
     - An ingestion CLI makes the table match the directory. It embeds new and changed chunks and deletes the chunks of removed documents, so a second run changes nothing. A new chunker version re-chunks everything.
     - Tests use a small fixture library and fake embeddings.
   - **Search:** `PGVectorStore` with `HybridSearchConfig`, which fuses full-text and vector search with Reciprocal Rank Fusion. Each result carries its document title and section, so answers can cite them.
6. **Duplicate check at capture:**
   - **Today:** the capture review compares each recognized item with every stored item, in the browser, using `calculateItemSameness()` in `frontend/src/utils/itemSameness.ts`.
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
7. **LangChain setup** ([ADR-0005](../adr/0005-langchain-without-langgraph.md)):
   - **Chat model:** `openai/gpt-5.6-luna` through `ChatOpenRouter` from `langchain-openrouter`, set by one backend setting (`CHAT_MODEL`). As with recognition, no request can choose a model. It is a provisional choice (D6), listed in [debt.md](../debt.md).
     - Amazon Bedrock, one of the model's three providers on OpenRouter, serves it without structured output. The backend therefore sets `require_parameters` in `ChatOpenRouter`'s `openrouter_provider`, so that OpenRouter skips any provider that would ignore a request parameter.
   - **Embeddings:** `voyageai/voyage-4-lite` through OpenRouter, set by `EMBEDDING_MODEL`. It is a provisional choice (D4), listed in [debt.md](../debt.md).
     - The model's default dimension, confirmed by the first call, fixes n.
     - `langchain-openrouter` 0.2.9 provides only a chat model. First try `OpenAIEmbeddings` from `langchain-openai` against OpenRouter's endpoint, with `check_embedding_ctx_length=False`, so that it sends text rather than OpenAI token IDs. If that does not work, write a small `Embeddings` class.
   - **Usage:** record tokens and cost for every model call. `ChatOpenRouter` puts OpenRouter's reported cost in `response_metadata["cost"]`.
   - **Guardrails:**
     - A Ruff `banned-api` rule forbids importing `langgraph`. Add it together with the first LangChain dependency.
     - LangSmith tracing stays off.
   - **Tests:** unit tests stay offline, using `DeterministicFakeEmbedding` and a fake chat model from `langchain-core`. Vector search tests run against the Postgres test container. Only the eval calls real models.
8. **API and UI:**
   - `GET /api/search?q=…` returns item IDs with scores.
   - `POST /api/items/duplicates` takes the unsaved items from the capture review and returns candidate item IDs with their similarity.
   - A search bar on `/inventory`. Results open the item cards.
   - The capture review keeps its "Similar Items Detected" warning, now fed by the API.
     - It asks again, debounced, when the user edits a field the template uses.
     - Delete `frontend/src/utils/itemSameness.ts`. Its `findSimilarItemGroups()` has no callers today.
   - The knowledge base has no endpoint. The Stage 5 assistant is its only user, and the eval calls its retriever directly.

## Acceptance criteria

- The agreed queries return relevant items from the correct catalog. Metrics, for example recall@5 and MRR, are reported per query class, for full-text only, vector only and hybrid.
- Items that were edited or deleted do not produce stale results, and a test covers this.
- The evaluation records expected matches, missed items and irrelevant results.
- The knowledge-base questions find their expected sections. Recall and MRR are reported for each chunking setting.
- The library is committed, and a second ingestion run changes nothing.
- The duplicate check reports precision and recall on the labeled pairs at the chosen threshold. The threshold is recorded with the embedding model and template version.
- The capture review no longer uses the word-overlap check.
- The feature can be demonstrated from `backend/` with the seed data and the committed library alone.
