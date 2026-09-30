# Stage 4 — Hybrid search, knowledge base and duplicate check (LangChain)

**Status:** Done · **Depends on:** Stage 3a · **Decisions:** [ADR-0005](../adr/0005-langchain-without-langgraph.md), [ADR-0007](../adr/0007-postgres-pgvector.md), [ADR-0012](../adr/0012-own-catalog-search-and-embeddings.md) · **Course:** [course.md](../course.md)

## Goal

Answer queries such as "Where is my Kindle?", "Show me my trousers" or "Find something similar to these pants" from the user's catalog. The search is hybrid: it analyzes the query first, then searches by name, text, metadata and meaning. The app has no search UI today, because the PRD's "search by description" was never built, so this stage adds both the backend and the UI.

The stage also builds a knowledge base: a library of advice on belongings, written for this repository, chunked and searchable. The Stage 5 assistant uses both searches.

Finally, the stage moves the capture screen's duplicate check onto the item embeddings. The current word-overlap check is unreliable.

## Scope

**In scope:** the chat and embedding clients, item embeddings and their lifecycle, hybrid catalog search with query analysis, the knowledge base with its library, chunking and ingestion, the duplicate check on the backend, the search bar and the capture review on the new endpoints, the eval, and the course documentation that this sprint needs early.

**Out of scope:**

- the assistant, its tools and the `langchain` package (Stage 5). `langgraph` is not installed yet either.
- an endpoint for the knowledge base. The Stage 5 assistant is its only user, and the eval calls its search directly.
- approximate vector indexes, and GIN or trigram indexes (4.2)
- queries and documents in other languages *(not planned since 2026-09-27, when their backlog entry left)*
- comparing embedding models (D4) or chat models (D6). The eval runs with the configured models, and [debt.md](../debt.md) keeps both entries.

## Downloads

The author approves these before step 3 of the commit sequence. Steps 1 and 2 need no downloads, and neither does the frontend.

| What | Kind | Why |
|------|------|-----|
| `langchain-core` 1.6 | Python, runtime | the `Embeddings` interface, structured output and `Document` |
| `langchain-openrouter` 0.2.9, which pulls in the `openrouter` SDK 0.11 | Python, runtime | `ChatOpenRouter`, the chat model for query analysis |
| `langchain-postgres` 0.0.18, which pulls in `psycopg[binary]` 3, `psycopg-pool` and `numpy` | Python, runtime | `PGVectorStore` with `HybridSearchConfig`, for the knowledge base |
| `pgvector` 0.3 | Python, runtime | the `Vector` column type for SQLAlchemy. `langchain-postgres` pulls it in and pins it below 0.4. It is declared because the ORM models import it. |
| `langchain-text-splitters` 1.1 | Python, runtime | chunking the library |

- **pydantic goes down from 2.13 to 2.12.** The newest `openrouter` SDK that `langchain-openrouter` accepts, 0.11.46, pins `pydantic<2.13`. Nothing else needs 2.13: FastAPI, pydantic-settings and deepeval all accept 2.12. Step 3 runs the whole test suite on 2.12 before any code uses the new packages.
- `langsmith` comes with `langchain-core`. Tracing stays off (4.1). *(Since 2026-09-30, ADR-0005 decides only about LangGraph, and [ADR-0015](../adr/0015-langsmith-tracing.md) traces the assistant's runs to LangSmith when `LANGSMITH_API_KEY` is set.)*
- Not added: `langchain` and `langgraph`, which wait for Stage 5, and `langchain-openai`, which our own embeddings client makes unnecessary (4.1).
- No new Docker image. The pinned `pgvector/pgvector` image already has both extensions.

## 4.1 Configuration and model clients

- **Settings** in `app/config.py`:

  | Variable | Default | Notes |
  |----------|---------|-------|
  | `CHAT_MODEL` | `openai/gpt-5.6-luna` | Provisional (D6 in [debt.md](../debt.md#provisional-chat-model-d6)) |
  | `EMBEDDING_MODEL` | `voyageai/voyage-4-lite` | Provisional (D4 in [debt.md](../debt.md#provisional-embedding-model-d4)) |

  - The app refuses to start with a model that `app/llm/model_catalog.py` does not list, as with `RECOGNITION_MODEL`. No request can choose a model.
  - Both use `OPENROUTER_API_KEY` and `OPENROUTER_BASE_URL`. `.env.example` gains empty entries for the two variables.
  - The timeouts are constants: 10 seconds for a query analysis and 15 for an embedding request. `OPENROUTER_TIMEOUT_SECONDS` stays recognition's.
- **Model catalog,** `app/llm/model_catalog.py`:
  - `CHAT_MODELS` maps each chat model to its lowest reasoning effort, `none` for `openai/gpt-5.6-luna`. Stage 5 adds the other D6 candidates, whose lowest effort is `low`.
  - `EMBEDDING_MODELS` maps each embedding model to its dimension, and to the duplicate threshold with the template version it was calibrated for (4.6).
  - A test checks that every model in `EMBEDDING_MODELS` has the dimension of the `vector(n)` columns. The app accepts only these models, so a model of another dimension fails without a migration.
- **Chat model:** `build_chat_model()` in `app/llm/chat.py` returns a `ChatOpenRouter` on an `openrouter` SDK client of our own. The client that `ChatOpenRouter` builds itself would attribute the calls to LangChain in OpenRouter's dashboard, and would time out after httpx's default of 5 seconds. Its `max_retries=0` does not turn off the SDK's retries either, which go on for up to an hour. Our client:
  - sends through the app's `httpx.AsyncClient`, with the key and base URL from `Settings`, and recognition's `APP_TITLE` in the `X-OpenRouter-Title` header
  - retries nothing, with `RetryConfig("none", …)`
  - gets the caller's timeout as `timeout_ms`, which bounds each phase of a request. `asyncio.timeout` bounds the whole call.
  - never logs. With `OPENROUTER_DEBUG` set, the SDK would log each request's headers, key included.

  The model gets:
  - `reasoning={"effort": …}` with the model's lowest effort. Query analysis needs no reasoning, and luna's default is `medium`.
  - `openrouter_provider={"require_parameters": True}`. Amazon Bedrock, one of luna's three providers, serves it without structured output, and this makes OpenRouter skip any provider that would ignore a parameter.
  - no `temperature`, which luna does not accept
  - the key once more, because `ChatOpenRouter` checks it even with a client of our own, and would read it from the environment otherwise

  Building a model takes about 10 ms, because the SDK also creates a sync httpx client that it never uses here. The app therefore builds it once, not per request.

  Structured output uses `with_structured_output(…, method="json_schema", strict=True, include_raw=True)`. The raw message carries the token counts in `usage_metadata` and OpenRouter's cost in `response_metadata["cost"]`, and `read_usage()` turns them into a `Usage`. A reply that does not parse keeps its raw message, so a billed failure still has its usage.
- **Embeddings:** `OpenRouterEmbeddings` in `app/llm/embeddings.py`, a small LangChain `Embeddings` class over httpx:
  - `POST /embeddings` on the OpenRouter base URL, through the app's `httpx.AsyncClient`, with the model and a list of texts, at most 100 per request. It sends recognition's `APP_TITLE` and retries nothing, and `asyncio.timeout` bounds the whole request.
  - `embed()` returns the vectors with the `Usage` for the usage records. `aembed_documents()`, which batches the texts, and `aembed_query()` serve LangChain and drop the usage. The sync methods raise `NotImplementedError`, because the app is async.
  - errors with the existing codes: `provider_timeout`, `provider_error`, and `not_configured` without a key. A response with the wrong number of vectors, with indexes that do not match the texts, with vectors of the wrong dimension, or with NaN or infinity, which pgvector rejects, is a `provider_error` that keeps the response's usage.
  - Queries go with `input_type` `query` and everything else with `document`, because the spike shows that the parameter reaches the model.
  - **Why not `OpenAIEmbeddings`:** it drops the usage and cost that OpenRouter reports, and it would add `langchain-openai` and the `openai` SDK for one request ([ADR-0012](../adr/0012-own-catalog-search-and-embeddings.md)).
- **Spike,** on 2026-09-25, in step 4: a throwaway script embedded two short texts in five requests, for $0.000001 in all. It was not committed. It found:
  - n = 1024, the model's default dimension. The vectors have unit length.
  - that `input_type` reaches the model. The same text gets the same vector twice without the parameter, but the cosine between no `input_type` and `query` is 0.71, and between `query` and `document` 0.76.
  - a single provider, VoyageAI by MongoDB. `provider.require_parameters` changes nothing, so the client does not send it.
  - that the response reports its cost in `usage.cost`, about $0.02 per million tokens, and that each vector has its `index`
- **Usage records:**
  - Every model call writes a `usage_records` row, billed failures included, as recognition does. `UsageKind` gains `query_analysis` and `embedding`.
  - `GET /api/usage` is unchanged, and each model call counts as one billed request. A search therefore counts twice.
  - The embedding after a save and the backfill write their rows in their own sessions.
  - The knowledge-base ingestion writes no rows, because the library belongs to no account. It prints its tokens and cost instead.
- **Guardrails:**
  - Ruff: `TID` joins `select`, and `[tool.ruff.lint.flake8-tidy-imports.banned-api]` bans `langgraph`, with a message that points to ADR-0005. Step 3 checks that the rule also catches `from langgraph.graph import StateGraph`.
  - LangSmith: nothing sets its tracing variables, and `Settings` reads `.env` without copying it into the environment.
- **Modules:**
  - `app/llm/`: `model_catalog.py`, `chat.py` and `embeddings.py` *(and, since 2026-09-27, `openrouter.py`: `APP_TITLE`, `round_cents()` and `upstream_error_message()`, which the clients imported from recognition until then)*
  - `app/search/`: `template.py`, `index.py` for the embedding lifecycle, `backfill.py`, `query.py` for `CatalogQuery` and its analysis, `catalog.py` for the search query, `duplicates.py`, `schemas.py` and `router.py`
  - `app/knowledge/`: `chunking.py`, `store.py`, `ingest.py` and `search.py`
  - `backend/knowledge/`: the library
  - `backend/evals/search/`: the eval

## 4.2 Schema

One migration, in step 5. *(Squashed into the initial migration, `Create the schema`, on 2026-09-27, together with the Stage 3 migrations, because no database held data yet.)*

- **Extensions:** `CREATE EXTENSION IF NOT EXISTS` for `vector` and `pg_trgm`. Creating `vector` needs a superuser. The local `loot_explorer` role is the image's superuser, and so is the test container's user. A database without that right needs an administrator to create the extension first.

**`item_embeddings`**, one row per item:

| Column | Type | Notes |
|--------|------|-------|
| `account_id`, `item_id` | `uuid` | the primary key. A foreign key to `items (account_id, id)` with `ON DELETE CASCADE`. |
| `embedding` | `vector(1024)` | the dimension of `voyageai/voyage-4-lite`, from the spike (4.1) |
| `model` | `text` | the embedding model |
| `template_version` | `integer` | 4.3 |
| `text_hash` | `bytea` | SHA-256 of the embedded text |
| `created_at` | `timestamptz` | |

The foreign key includes the account, so an entry cannot point into another account, and deleting an item or an account deletes its entries.

**`items.search_tsv`**, a generated `tsvector` column with the `english` configuration:

- weight A: `name`
- weight B: `description` and `tags`
- weight C: `category`, `color` and `material`
- A generated column accepts only immutable functions, and `array_to_string()` is only stable. The migration therefore adds a one-line SQL function, declared immutable, that joins the tags. For `text[]`, that declaration is true.
- The ORM model defers the column, so the item API never loads it.
- *(Removed on 2026-09-27 with the catalog's full-text channel (4.4), together with `join_tags`, by editing the initial migration in place, because no database held data yet.)*

**`knowledge_chunks`**, shared by all accounts, in the layout that `PGVectorStore` reads:

| Column | Type | Notes |
|--------|------|-------|
| `id` | `uuid` | a UUIDv5 of the embedding model, the chunker version, the document path and the content's SHA-256. The same chunk always gets the same ID, and a changed chunk gets a new one. The table has no model column, so a new `EMBEDDING_MODEL` changes every ID. |
| `content` | `text` | the embedded text: the title, the section path, the tags, then the chunk |
| `embedding` | `vector(1024)` | |
| `content_tsv` | `tsvector` | `PGVectorStore` writes it with `to_tsvector('english', content)`. It cannot be a generated column, because the store inserts into it. |
| `document_path` | `text` | relative to `backend/knowledge/` |
| `title` | `text` | from the front matter |
| `section_path` | `text` | the headers, joined with ` > ` |
| `chunker_version` | `text` | such as `v1-1500-150` |

- **No new indexes:** no HNSW index, no GIN index on either `tsvector`, and no trigram index. A catalog of a few hundred items and a library of a few hundred chunks are scanned in milliseconds. An HNSW index would also need iterative scans, because pgvector applies filters after the index scan.
- The ORM models declare all of it, so `alembic check` keeps passing.
- `migrations/env.py` turns on `compare_server_default`, so that the check also compares the generated column's expression. Alembic only warns about a difference, and `tests/test_db.py` turns the warning into a failure. The model therefore writes the expression as Postgres prints it back, casts included.

## 4.3 Embedding text and index lifecycle

- **Template,** version 2, in `app/search/template.py`: one line per field, in this order, with empty fields left out. For the example item of Stage 3a:

  ```text
  Name: Canvas tote bag
  Category: Bags & Luggage
  Description: Natural canvas shopping tote with long handles
  Tags: tote, canvas, shopping
  Color: beige
  Material: canvas
  ```

  - *(Version 1, until 2026-09-27, put the long description in a `Details:` line after the description. Merging the two descriptions made version 2, with the lines above.)*
  - The category is its label from `CATEGORY_PROMPT_HINTS`, because a model knows "Bags & Luggage" better than `bags`. A label change is therefore a template change, and the comment in `constants.py` says so.
  - An entry is stale when its text hash, template version or model differs from what the item would get now.
  - The duplicate check (4.6) fills the same template from a recognized item.
- **Save** (`PUT /api/items/{id}`):
  - `save_item()` renders the template, and in its transaction deletes the item's entry if it is stale. A search never meets a vector of old text.
  - After the commit, a FastAPI background task embeds the text as a document, if the item has no current entry.
  - The task opens its own session from the app's session factory, a dependency that the tests override, so that it does not depend on when FastAPI closes the request's session.
  - The task writes the entry only if the item still has the embedded text. It locks the item with `SELECT … FOR UPDATE`, renders the template again, compares the hashes and upserts. A second save during the task therefore never ends up with the first save's vector.
  - The task records the usage. The request's log line is written by then, so a failure logs a line of its own, `item embedding`, with `embedding_error`, the error code only, or `embedding_store_error`, the type of the database error. The backfill repairs the entry later.
  - Changes outside the template, such as the price or a new photo, keep the entry.
- **Delete:** the foreign key deletes the entry with the item.
- **Backfill:** `uv run python -m app.search.backfill` embeds every missing and stale entry. `--all` re-embeds everything.
  - It works per account, with at most 100 texts per request, and records the usage of each request for its account.
  - It compares the hashes under the row lock, as the task does. An item saved during its request keeps the entry of its save, and the summary counts it.
  - The first failed request stops it with exit status 1, after recording what the request billed. The entries of the earlier requests stay.
  - It prints counts, tokens and cost, never an account ID.
  - It carries a model or template change to the stored items, and repairs failed background tasks.
- **Seed:** `app.seed` embeds the seed items in one request after loading them, and records the usage for the new account. Without an OpenRouter key, or when the request fails, it leaves the embeddings out and says so on stderr, because stdout carries the token. The backfill adds them later. The seed tests mock the request.

## 4.4 Hybrid catalog search

*(On 2026-09-27, the query analysis left the search, and with it the filters, the name channel, the container and `similarTo`. `search_catalog(session, account_id, query, embedding)` now takes the raw query and runs the full-text and the vector channel over it, fused: the eval's "fused" configuration, which scored a recall@5 of 95% in step 12 against the hybrid search's 93%. The analysis was the slower and costlier of a search's two calls, a wrong filter hid items (Known limits), and the Stage 5 assistant gets `list_catalog`, an exact selection, for the listing queries instead ([Stage 5](stage-5-assistant.md)). `app/search/query.py`, the `pg_trgm` extension and the usage kind `query_analysis` went with it.)*

*(Later on 2026-09-27, the full-text channel and the fusion left too. `search_catalog(session, account_id, embedding)` ranks the items by the cosine distance to the query's embedding alone, at most 10, with ties broken by name. The eval had shown that the full text changed no score (4.9), and the search bar, whose fallback to the query's words the channel served, left the same day (4.8). Hybrid search, one of the course's hard optional tasks, stays in the knowledge base (4.5). `items.search_tsv` and `join_tags` went with the channel (4.2).)*

- **`CatalogQuery`,** in `app/search/query.py`, describes one search:

  | Field | Type | Meaning |
  |-------|------|---------|
  | `names` | list of strings | item names, brands or models that the query mentions, such as "kindle" |
  | `categories` | list of category keys | |
  | `colors` | list of colors | the recognition colors |
  | `container` | string or null | a container's name, as in "what is in my toolbox" |
  | `similarTo` | string or null | an item's name, as in "something like my denim jacket" |
  | `text` | string | the descriptive rest of the query |

  - A list matches any of its values, and every field that is set must match.
  - Every field is required, and the model forbids extra fields, as strict structured output demands. `extra="forbid"` is what adds `additionalProperties: false` to the schema. An empty list or `null` means that the query does not say.
  - The field descriptions list the category keys with their labels, so that the model maps "trousers" to `clothing`.
  - Limits on the lists and strings are checked after parsing, and a result that breaks them counts as a failed analysis. Stage 5 relies on the same checks, because its agent fills `CatalogQuery` directly.
- **Analysis:** `QueryAnalyzer.analyze()` asks the chat model to fill `CatalogQuery` from the raw query. The system prompt treats the query as data to parse, never as instructions.
  - It gets 10 seconds.
  - If it fails, the search runs with `CatalogQuery(text=<the raw query>)` and nothing else set, and the request log gets `analysis_error` with the code. A billed failure still writes its usage row.
  - An analysis that sets nothing at all gets the same fallback.
  - The Stage 5 agent fills `CatalogQuery` as the arguments of `search_catalog`, so a chat turn needs no analysis call.
- **Channels,** each filtered by the account:
  - **Filters:** `category = ANY(…)` and `lower(color) = ANY(…)`, and for a container, `stored_in` equal to its ID. They narrow every other channel.
    - A container resolves among the account's items marked as containers, with the name channel's similarity and threshold, against each item's color and name together. The best match wins.
    - Step 12 added the color. By name alone, "white USB-C cable" matched the black braided cable better than the white one.
    - A container name that resolves to nothing is dropped, and its words join the full-text query.
  - **Name:** `word_similarity()` from `pg_trgm` between each of the query's names and the item name, taking the best. It tolerates typos and partial names: "kindel" scores 0.57 against "Kindle Paperwhite", and "macbook" 1.0 against "MacBook Air 13-inch".
  - **Full text:** `plainto_tsquery('english', …)` over the names and the text, so that an item needs every word. `ts_rank_cd` over `search_tsv` ranks the matches, top 20. Until step 12, an item needed only some of the words (4.9).
  - **Vector:** cosine distance between the query embedding and the item embeddings, top 20.
    - The query embedding comes from the raw query. It is requested in parallel with the analysis, so a search waits for the slower of the two calls.
    - `similarTo` resolves by name like a container, among all items. The item's stored embedding then replaces the query embedding, and the item itself leaves the results. If the item has no embedding yet, the raw query's embedding stays.
    - A `similarTo` that resolves to nothing keeps the raw query's embedding, and its words join the full-text query.
- **Ranking:**
  - Items whose name scores at or above the name threshold come first, best first.
  - Reciprocal Rank Fusion orders the rest from the full-text and vector rankings. Each ranking adds 1 / (k + rank) to an item's score, starting with k = 60. Ties break by name.
  - A query that ranks by names alone, with no text and no `similarTo`, returns only its name matches when there are any. The vector channel would pad them with items at any distance, as the real search of step 7 found. Step 12 added this rule.
  - A search returns at most 10 items.
  - A query with filters only, such as "all my blue clothing", skips the ranking and lists every matching item, by name.
  - Step 12 kept the name threshold at 0.5, k at 60 and both depths at 20 (4.9).
- **Implementation:** `search_catalog(session, account_id, query, embedding)` in `app/search/catalog.py`, one function over SQLAlchemy Core. It is neither `PGVectorStore` nor a `VectorStore` of our own, which departs from [ADR-0007](../adr/0007-postgres-pgvector.md). [ADR-0012](../adr/0012-own-catalog-search-and-embeddings.md) records why:
  - `PGVectorStore` filters only on columns of its own table, and the catalog needs filters on `items`, a name channel and a reference item.
  - A `VectorStore` searches by a string or a vector, not by a `CatalogQuery`. Its callers, the search route, the Stage 5 tool and the eval, need nothing else from that interface.

  The eval calls the same function with some channels switched off.
- **Real search,** on 2026-09-25, in step 7: a throwaway script seeded a throwaway database with real embeddings and sent seven of the catalog cases through `POST /api/search`, for $0.0014 in all, with the seed's embeddings. It was not committed. It found:
  - that the analysis set the fields that each query needs: names for "Where is my Kindle?", "kindel paperwhite" and "macbok", `clothing` and `blue` for "All my blue clothing", the container for "What's in my toolbox?", `similarTo` for the cargo pants, and only `text` for "something to keep me dry in the rain"
  - every expected item among the results. The name cases found their item first, and the two listing cases returned exactly their expected items.
  - that a query with a name match still fills its 10 results from the vector channel, which ranks items at any distance. The eval's irrelevant results show what that costs.
  - that a search takes 1.4 to 2.2 seconds, mostly the analysis, and costs about $0.0002. The analysis takes about 720 prompt and 35 completion tokens.

## 4.5 Knowledge base

- **Library:** 15 Markdown documents in `backend/knowledge/`, of about 1,000 words each, in several sections.
  - Each starts with front matter: a `title`, and `tags` such as the materials it covers.
  - The topics: care-label symbols, wool knitwear, cotton and denim, waterproof outerwear, leather shoes, other leather goods, sneakers and rubber boots, moths and other pests, seasonal storage, lithium-ion batteries, cleaning electronics, simple clothing repairs, decluttering, cost per use, and packing a suitcase.
  - A model writes them for this repository. Nothing is copied from websites, manuals or books.
  - The author reviews each document before it is committed, because wrong care advice can damage belongings. Drafts stay out of the repository until then.
  - Before that review, a fact check by models compared the advice of all 15 drafts with sources such as manufacturers, standards, the CDC, the EPA, ICAO and IATA. It fixed 31 points in 14 drafts. The 10 serious ones included the precautions for waterproofing sprays and for mold, the fire safety of a stored e-bike battery, and the 2026 power-bank rules, which were checked against ICAO's page and IATA's guidance of 31 March 2026. The author approved the library on 2026-09-25.
  - The library makes 291 chunks at 500 characters and 121 at 1,500, enough for chunking to matter. The 1,500 setting keeps every section whole but the longest, the 1,919 characters on flying with batteries, which it splits in three.
- **Chunking,** in `app/knowledge/chunking.py`:
  - `MarkdownHeaderTextSplitter` splits on `#`, `##` and `###` and keeps the header path. `RecursiveCharacterTextSplitter` then splits long sections, with overlap.
  - The header splitter joins a section's paragraphs with a Markdown line break, `"  \n"`. The chunker turns it back into a blank line, so that the second split cuts between paragraphs first.
  - Each chunk's `content` starts with the document title, the section path and the tags, then the chunk's text. The same text is embedded and indexed for full text. The text before a document's first header has no `Section` line.

    ```text
    Title: Caring for wool sweaters
    Section: Drying wool > Drying on a rack
    Tags: clothing, wool

    A mesh rack lets air reach both sides of the sweater, so it dries evenly.
    ```

  - A document without front matter, a title or tags, with another front matter key, or without text stops the chunking with an error that names it.
  - The eval compares two settings: 500 characters with an overlap of 50, and 1,500 with 150. Step 12 kept 1,500 with 150, so the chunker version is `v1-1500-150` (4.9). The `v1` changes with the content's format, so that the ingestion replaces every chunk.
- **Store,** in `app/knowledge/store.py`: `PGVectorStore` over `knowledge_chunks`, on the app's engine through `PGEngine.from_engine()`, so that it shares the app's connection pool ([ADR-0007](../adr/0007-postgres-pgvector.md)).
  - The ID, content and embedding columns, and the metadata columns `document_path`, `title`, `section_path` and `chunker_version`. There is no JSON metadata column.
  - `HybridSearchConfig` with `tsv_column="content_tsv"`, the `english` configuration and `reciprocal_rank_fusion`.
- **Ingestion:** `uv run python -m app.knowledge.ingest` makes the table match the directory.
  - It chunks every document and derives each chunk's ID. It embeds and adds the chunks whose IDs are missing, with `aadd_embeddings()`, in requests of up to 100 texts. Then it deletes the chunks that no document produces any more, with `adelete()`.
  - A second run changes nothing and calls no model. A new chunker version or embedding model changes every ID, so everything is chunked and embedded again.
  - A document that cannot be chunked, or two chunks with the same ID, stop it before any change.
  - A failed request stops it before the deletion. The chunks of the earlier requests stay, so the next run embeds only the rest.
  - It prints the documents, the chunks, what it added and deleted, the requests, the tokens and the cost. The library belongs to no account, so no usage is recorded.
- **Search:** `search_knowledge(store, embeddings, question, k=5)` in `app/knowledge/search.py`.
  - It embeds the question itself and calls `asimilarity_search_by_vector()` with a new `HybridSearchConfig` whose `fts_query` is the question. `asimilarity_search()` would write the first question into the store's shared config, and every later search would reuse its full-text query. That is a bug in 0.0.18.
  - Each result carries the chunk ID, the document path, title and section path, and the text, so that Stage 5 answers can cite them. The caller gets the embedding's usage and records it for its account.
  - The store's full-text side uses `plainto_tsquery`, so a chunk must contain every word of the question.
- **Fallback:** `PGVectorStore` runs on the app's asyncpg engine, as the tests of step 10 show. A small `VectorStore` of our own over the same table was to replace it, as ADR-0007 allows, if the eval showed that its full text rarely matches. Its full text matched 10 of the 22 questions, but the vector side alone already ranked an expected section first for every question, so no full text could raise the scores. The store stays (4.9).
- **Tests** use a small fixture library in `tests/fixtures/knowledge/` and `DeterministicFakeEmbedding` from `langchain-core`. Each write of the store commits on a connection of its own, which a test's rollback cannot undo, so a fixture empties the table after each test.

## 4.6 Duplicate check

- `find_duplicates()` in `app/search/duplicates.py` fills the template for each unsaved item, and embeds them all in one request. They are embedded as documents, like the stored items, because both sides are item descriptions. Each is then compared with the account's item embeddings by cosine similarity.
- It returns up to three candidates per item, at or above the threshold, best first.
- **Threshold:** in `EMBEDDING_MODELS`, with the model and the template version it was calibrated for (4.1). No setting and no request changes it.
  - **Calibration** uses the eval's labeled pairs (4.9): the highest threshold at which recall reaches 0.9, with the precision there reported next to it.
  - Step 12 calibrated 0.85 for `voyageai/voyage-4-lite` and template version 1, in a run on 2026-09-25. Of the 28 captured items that show a seed item, 26 find it among their candidates, a recall of 0.93, and 26 of the 29 candidates are right, a precision of 0.90. At 0.90, recall falls to 0.89.
  - *(Template version 2 of 2026-09-27 took the threshold over without a new calibration. [debt.md](../debt.md#duplicate-threshold-not-calibrated-for-template-version-2) holds the entry.)*
  - Steps of 0.01 would give 0.89 by the same rule, with no wrong candidate from 0.87 up. That is 0.01 below the lowest similarity of a pair that it keeps, the bicycle's 0.8998, which fits 28 pairs too closely. The steps of 0.05 leave a margin of 0.05.
  - A test fails when the template version differs from the calibrated one, so a template change forces a new calibration. So does a new model, which needs an entry of its own.
- **Warning only:** embeddings measure how alike two descriptions are, not whether two photos show one object. Two identical black T-shirts look like duplicates, so the UI warns and the user decides. Nothing is merged or blocked.
- An item without an embedding, such as one whose background task failed, cannot be found until the backfill runs.

## 4.7 API

| Method and path | Success | Errors |
|-----------------|---------|--------|
| `POST /api/search` | 200 `{ "itemIds": […], "query": CatalogQuery or null }` | 400 |
| `POST /api/items/duplicates` | 200 `{ "results": [{ "key": "…", "candidates": ["<item ID>", …] }] }` | 400, 502, 503, 504 |

- **`POST /api/search`:**
  - The body is `{ "query": "…" }`, not blank and at most 500 characters. It is `StorableText`, because Postgres receives it.
  - `itemIds` come in rank order. `query` is the `CatalogQuery` that the search applied, so that the UI can show the filters. A container or `similarTo` that resolved to nothing is `null` in it, with its words in `text`. `query` itself is `null` when the analysis failed or set nothing.
  - **Why `POST`:** the query stays out of the URL, and so out of uvicorn's access log, which records URLs next to client IPs ([D3](../debt.md#privacy-and-legal-terms-d3)).
  - No provider failure fails a search. A failed analysis falls back to the raw query (4.4), and a failed query embedding drops the vector channel, with `embedding_error` in the request log.
  - *(Since 2026-09-27, the response is `{ "itemIds": […] }`, without `query`, and the summary shows the count alone. The analysis left the search (4.4), so the query's embedding is a search's one model call, and `analysis_error` is gone from the log line.)*
  - *(Removed later on 2026-09-27, with the search bar (4.8). `search_catalog()` stays, without an endpoint, for the Stage 5 assistant's tool ([Stage 5](stage-5-assistant.md)).)*
- **`POST /api/items/duplicates`:**
  - The body is `{ "items": [{ "key", "name", "description", "category", "tags", "color", "material" }] }`, with 1 to 100 items and the types and limits of `ItemInput`. `key` is the client's ID for an unsaved item, a string of up to 100 characters, and each item needs a key of its own.
  - Each item gets a result, in the request's order, which repeats its key.
  - Errors: 504 `provider_timeout`, 502 `provider_error` and 503 `not_configured`, as with recognition.
- **Both routes** need the token and `X-Requested-With`, and their bodies are `StrictApiModel`s, so an unknown field is a 400. `openapi.json` and the frontend types are regenerated in the same step.
- **Logs:** neither the query nor the item fields reach a log line. The request log of a search gets the query's length, the number of results, and any `analysis_error` or `embedding_error`. That of a duplicate check gets the number of items and of candidates.

## 4.8 Frontend

- **API client:** `src/api/searchApi.ts`, with `searchItems()` and `findDuplicates()` over `apiRequest()`. Their hooks live in `itemQueries.ts`, with keys under `ITEM_QUERY_KEY`, so that every catalog write refreshes them.
  - Both queries set `staleTime: Infinity`. With the defaults, a query goes stale at once, and a window that regains focus would repeat a billed search. They refresh only when a catalog write invalidates them, or on a retry.
- **Search bar** in `HomeItemList`, on `/inventory`:
  - A form with an input and a submit button. It searches on submit, not while typing, because each search makes two model calls.
  - The results replace the list, in rank order, in either view. They are mapped from the item cache by ID, so an item deleted meanwhile drops out.
  - A summary line shows the number of results and the filters that the search applied, such as "Clothing · blue". A clear button brings back the full list.
  - The query lives in the history entry's state, not in the URL. Back from an item therefore brings the results back, and no query reaches a URL.
    - A new search or the clear button replaces the list's entry, so searches do not pile up in the history.
    - An item opened from the list marks its own entry. Its back button then goes back in the history instead of opening `/inventory` anew, so the app's back button brings the results back too.
  - A failed search shows `LoadError` with a retry button, and a search without results shows a short notice.
  - Test IDs: `item-search-form`, `item-search-input`, `item-search-submit`, `item-search-clear` and `item-search-summary`.
  - *(Removed on 2026-09-27, with `POST /api/search`, `itemListHistory.ts`, `searchItems()` and its query hook, and `tests/inventory-search.spec.ts`. The Stage 5 assistant's chat replaces the search bar, so that the app has one way to ask about its items ([Stage 5](stage-5-assistant.md)). The list keeps its views and its sort, and Back from an item opens `/inventory` again.)*
- **Capture review:**
  - One query sends the template fields of all pending items, ignored ones included as today, and its key holds those fields. An edit to one of them asks again. No debounce is needed, because the fields change only when a section dialog or the editor saves.
  - `placeholderData: keepPreviousData` keeps the old warnings while it asks again.
  - The warning keeps today's look, with the avatars, the name tooltips and the overlay's `similarItemIds`. The candidate IDs map to stored items through `useAllItems()`, and `SimilarExistingItem` loses its `score`.
  - A failed check shows a notice with a retry button, `capture-similar-check-error` and `capture-similar-check-retry`. It never blocks saving.
  - The check is off while the review saves. Each save refreshes the item queries, and a check then would repeat its billed request and find the items just saved. A save that fails partway leaves some pending items stored, so candidates that are pending items are dropped.
  - Delete `src/utils/itemSameness.ts`, `CAPTURE_SIMILAR_ITEM_THRESHOLD`, `CAPTURE_SIMILAR_ITEM_LIMIT` and `toComparableItem()`.
- **Playwright:** this plan asks for these specs. They mock the API with `page.route`.
  - The new `tests/inventory-search.spec.ts` covers a search with its order and summary, clearing it, Back from an item, no results, and a failed search with its retry. *(Deleted on 2026-09-27 with the search bar. It was the only spec that opened the item page.)*
  - In `tests/capture-recognition.spec.ts`, `beforeEach` also mocks `**/api/items/duplicates` with no candidates, because its `**/api/items` route does not match that URL. New tests cover the warning and a failed check.

## 4.9 Evaluation

The eval lives in `backend/evals/search/`, next to the Stage 2 eval.

- **Database:** each run starts a throwaway Postgres with testcontainers, from the image in `compose.yaml`, and migrates it. It loads the seed into a new account and ingests the library once per chunk setting. The development database is never touched.
- **Cases,** in `cases/`:
  - `catalog.json`: about 30 queries with their expected seed item IDs, in four classes: 8 name queries with partial names and typos, 8 listing and filter queries, 8 descriptive queries and 6 similarity queries. A case can list acceptable IDs, which count as neither missed nor irrelevant, such as the navy blazer (11) for "all my blue clothing".
  - `knowledge.json`: 22 questions, each with the sections that answer it, by document and section path. A chunk of any of them counts.
  - `duplicates.json`: the golden labels of the two Stage 2 photos that show a seed item, about 29, each with that item's ID. Labels with an uncertain match are left out of the scores. A captured item that matches any other golden label has no duplicate in the seed, and many of them are near misses, such as the black mini backpack against the black laptop backpack (27). A captured item that matches no golden label is left out too, because nothing says which item it shows.
  - Step 2 writes the catalog and duplicate cases before any search code exists, and a test checks every ID against the seed. Step 10 adds the knowledge-base cases with the library.
- **Captures:** `uv run python -m evals.search.capture` runs production recognition once on both Stage 2 photos, for about $0.05, and only with the author's approval. Its output is committed as `captures/<photo>.json`.
  - The Stage 2 `match()` pairs each captured item with a golden label by its box, so the pairs need no labeling by hand.
  - The Stage 2 results cannot serve instead, because they hold no tags, color or material.
  - A failed call writes nothing for its photo, and a run starts only when each photo that a pair names has its capture.
  - The round ran on 2026-09-25 with `google/gemini-3.5-flash-lite`, for $0.051. It found 37 items on `demo-clothing-01` and 30 on `demo-many-stuff-01`, and each item matched a different golden label with an IoU of at least 0.72. Each of the 29 pairs therefore has its captured item, and the other 38 items have no duplicate in the seed.
- **Configurations:**
  - Catalog: full text only, vector only, both fused without the analysis, and the whole hybrid search. *(Since 2026-09-27, without the hybrid configuration: the fused search is the app's, and the eval searches each query three ways. Later that day, the full-text and fused configurations left too, with the channel (4.4): the eval searches each query by its embedding alone.)*
  - Knowledge base: full text only, vector only and the store's hybrid search, at each chunk setting.
  - Duplicates: thresholds from 0.50 to 0.95, in steps of 0.05.
- **Metrics:**
  - Catalog: recall@5 and MRR@10 per class and configuration. Listing queries also get precision and recall over the whole result list, because the hybrid search lists every match.
  - Per case: the returned, missed and irrelevant IDs, so that each failure can be read.
  - Knowledge base: recall@5 and MRR@5 of an expected section, per chunk setting and configuration.
  - Duplicates: precision and recall at each threshold. An item counts as found when its seed item is among its candidates, and every other candidate is a false positive.
  - Latency per configuration, and tokens and cost per run.
- **Budget:** each call first checks the spend against `--max-cost-usd`, which defaults to $0.05. Once the spend reaches it, the run makes no further calls and writes what it has.
- **Failures:** a failed analysis, or a failed embedding of a query or a question, is recorded with its case, and the searches go on without it, as in `POST /api/search`. *(Since 2026-09-27, a catalog query whose embedding failed has no results.)* A failed request for the seed, the library or the captured items stops the run. It writes what it has, unless the seed failed.
- **Results:** `results/<date>-<hash>/`, as in Stage 2, with the metrics, the per-case results and a short summary.
- **Rules:**
  - `uv run python -m evals.search.run` and the capture command spend OpenRouter credits, so only the author starts them, as with the Stage 2 commands. `backend/AGENTS.md` says so.
  - `tests/test_eval_search.py` tests the harness offline, with respx and fake embeddings.
- **Outcome:** step 12 records for each channel whether it earned its place, and removes a channel that adds nothing.
  - **Bench:** on 2026-09-25, a throwaway bench, not committed, scored variants of the hybrid search on the catalog cases with the eval's scoring. It analyzed each query three times with each prompt and cached every call, so the variants themselves cost nothing. The numbers below compare each variant with the search as committed.
  - **Catalog channels:**
    - Name: without it, recall@5 stays the same, but MRR@10 of the name queries falls from 0.96 to 0.92. A name query then returns 7.2 items instead of 1.5, and the irrelevant items among the first five results of a non-listing query rise from 1.27 to 2.27 on average, because the rule for names alone needs the name matches. The channel stays.
    - Full text: with only some of the words, it ranked the laptop backpack and the tent above the trench coat for "something to keep me dry in the rain", because their long descriptions share more of its words. Recall@5 of all queries was 90.8%, against 91.7% without the channel. With every word, it scores the same as no channel. The rule above would remove it. The author kept it on 2026-09-25, with every word, for exact words, which the 30 queries do not test, and for hybrid search, one of the course's hard optional tasks (4.4).
    - Vector: without it, recall@5 falls from 91.7% to 58.6%, for the descriptive queries from 81% to 32%, and for the similarity queries to 0. The channel stays.
  - **Tuning:**
    - Resolving a container or `similarTo` by color and name raised recall@5 of the similarity queries from 72% to 89%, and of all queries from 88.3% to 91.7% (4.4).
    - Returning only the name matches of a query of names alone cut the irrelevant items among the first five results of a non-listing query from 2.27 to 1.27 on average, and the results of a name query from 7.2 items to 1.5. Recall and MRR stayed the same (4.4).
    - k from 1 to 100 changed nothing, nor did either depth from 10 to 40, or a name threshold from 0.5 to 0.7. At 0.3 and 0.4, wrong name matches got in. The constants therefore stay.
    - A vector depth of 5 raised the listing precision from 82% to 89%, with no loss of recall. It would also cut a descriptive query to five results from that channel, which no metric measures, so the depth stays at 20.
    - A cutoff 0.1 below the best vector similarity raised the listing precision to 96%, and cut the irrelevant items among the first five to 0.35, but cost the descriptive queries 3 points of recall@5. At 0.05, recall@5 of all queries fell by 10 points. A cutoff needs more queries than the 30 that score it, so it is left as a possible improvement.
    - Three variants of the analysis prompt's field descriptions raised the descriptive queries' recall@5 from 81% to as much as 94%. Each cost the name or the listing queries 8 points and added irrelevant results, so the prompt stays.
  - **Eval run:** the run of 2026-09-25 in `evals/search/results/2026-09-25-a0b4f0c36b7e/` scored the search after the tuning, for $0.0069. It analyzed each query once, so its numbers differ a little from the bench's averages of three.
    - **Catalog:** recall@5 of all queries was 33% with full text alone, 95% with vector alone and with both fused without the analysis, and 93% with the hybrid search.
      - The hybrid search ranked best, with an MRR@10 of 0.97 against 0.83. It listed the matches of a listing query with a precision of 82% and a recall of 100%, against 25% and 88% for vector alone, which returns 10 items for every query.
      - For a similarity query, vector alone ranked the named item itself first, so its MRR@10 there was 0.50. The hybrid search leaves that item out, and scored 1.00.
      - Its recall@5 of the descriptive queries was 81%, against 100% for vector alone, because the analysis set a wrong category for two of them. `sports` for "cycling gear" hid the city bike and the bike helmet, which are `mobility`, and `paper` for "something to read in bed" hid the Kindle.
      - An item rarely has every word of a raw query, so full text alone found little, and fused with the vector ranking it changed no score.
      - The hybrid search took 1.25 s at the median and 1.97 s at most, against 0.26 and 0.33 s for vector alone, because it waits for the analysis.
    - **Knowledge base:** at both chunk settings, recall@5 was 45% with full text alone, and 100% with vector alone and with the hybrid search, each with an MRR@5 of 1.00.
      - The full text matched 10 of the 22 questions, each time with an expected section. At 1,500 characters, it changed the order of 2 questions' results and no score.
      - With an expected section first for every question, the store's k of 60 and depths of 20 stay.
      - The rule above would remove the full-text side. The author kept the store's hybrid search on 2026-09-25, because it scores the same as vector alone and hybrid search is one of the course's hard optional tasks. The fallback of 4.5 is therefore not needed.
    - **Chunk setting:** both settings scored the same, and step 12 kept 1,500 with 150.
      - The 500 setting splits 92 of the 119 sections, and its first five results held 2.7 different sections on average, against 4.8 at 1,500. A Stage 5 answer therefore sees more of the library at 1,500.
      - A whole section also keeps its warnings next to its advice, and 121 chunks are fewer to embed than 291.
    - **Duplicates:** the run repeated the calibration of 4.6, with a recall of 0.93 and a precision of 0.90 at 0.85.

## 4.10 Backend tests

- **Model calls:** respx mocks `/chat/completions` and `/embeddings`. The tests also check the chat request: the model, the reasoning effort, `require_parameters`, the strict JSON schema, and no `temperature`.
- **Lifecycle:** a new item gets its entry. A change to a template field replaces the entry, and a change to any other field keeps it. A failed embedding leaves no entry, and the backfill adds it. A save during the background task leaves no old vector. Deleting an item deletes its entry.
- **Stale results:** after an edit, a search finds the item by its new text and no longer by its old text. After a delete, no channel returns the item.
- **Search:** each channel on its own, the filters, the container and `similarTo` resolution, the filter-only listing, and the fallback when the analysis fails or times out. Another account's items never appear.
- **Duplicates:** only candidates at or above the threshold, at most three, best first, from the requesting account only, and the error codes.
- **Knowledge base:** chunking of the fixture library. Ingestion is idempotent, embeds only the new chunks, deletes the chunks of a removed document, re-chunks for a new chunker version or model, and deletes nothing after a failed request. A second question does not reuse the first one's full-text query.
- **Configuration:** unknown models are rejected, and the embedding dimension matches the columns.
- **Logs:** no query text and no item field appears in the captured log output.
- **Contract:** `openapi.json` is up to date.

## 4.11 Course documentation

`docs/architecture.md`, in step 13, is the early Stage 6 documentation that the course review needs ([course.md](../course.md#assessment)):

- the components, and how a request flows between them
- the search and RAG pipeline: analysis, channels, fusion, chunking and ingestion
- the error scenarios, and how each one reaches the user
- the eval results, from this plan's Outcome
- the known limits and possible improvements, from this plan and [debt.md](../debt.md)

Stage 5 adds the agent and its tools, and Stage 6 completes the document.

## Paid calls

Only these steps call real models. The author approves a budget of $0.25 before step 4. The estimates use OpenRouter's listed prices.

On 2026-09-25, after step 6, the author moved to a new OpenRouter key and lifted the cap for the calls that a step needs, such as the real search of step 7. The eval runs of step 12 and the check of step 14 still start only with the author.

The same day, the author had the agent run the capture round and the eval runs of step 12. The tuning bench of step 12 (4.9) spent about $0.07 on its query analyses. A trial run of the eval on the library's drafts cost $0.0068, and the run that 4.9 records $0.0069.

On 2026-09-27, the author had the agent run the check of step 14. Its 19 requests cost $0.027, and the ingestion of the library $0.0005.

| Call | Step | Estimate |
|------|------|----------|
| The embedding spike | 4 | under $0.001 |
| One real search through the API | 7 | about $0.0003 |
| The capture round: recognition of both photos | 12 | about $0.05 |
| The eval's embeddings: the seed, the library at both settings, the queries | 12 | under $0.01 |
| The eval's query analysis | 12 | about $0.01 |
| A second eval run after tuning | 12 | about $0.02 |
| The local end-to-end check: one recognition and a few searches | 14 | about $0.03 |
| **Total** | | **about $0.10** |

The seed command also embeds the seed items, for about $0.0002, whenever the author runs it.

## Commit sequence

Each step is pushed when it is done. A step may take more than one commit, because moves and renames stay separate from behavior changes. At the author's request, `main` got steps 1 to 13 in one merge on 2026-09-27, before step 14. Step 14 needs a merge of its own.

The author accepted [ADR-0012](../adr/0012-own-catalog-search-and-embeddings.md) and the paid-call budget on 2026-09-25, before step 4.

1. Detail this plan.
2. The catalog and duplicate eval cases, with a test of their IDs against the seed.
3. Dependencies, pydantic 2.12 and the Ruff `langgraph` rule.
4. Settings, the model catalog, the chat and embedding clients and the new usage kinds. The spike fixes n.
5. The migration: the extensions, `item_embeddings`, `items.search_tsv` and `knowledge_chunks`.
6. The template and the index lifecycle: the save path, the backfill and the seed.
7. Catalog search: `CatalogQuery`, the analysis, the channels, the ranking and `POST /api/search`. Then one real search through the API.
8. The duplicate check and `POST /api/items/duplicates`.
9. Frontend: the search bar, the capture review on the API, the deletions and the specs.
10. The knowledge base on the fixture library: chunking, store, ingestion and search. Then the library, after the author's review, and the knowledge-base cases.
11. The eval harness and the capture command, tested offline.
12. With the author: the capture round and the eval runs. They set the name threshold, the fusion parameters, the chunk setting and the duplicate threshold, and their results are committed.
13. `docs/architecture.md`.
14. Mark the stage done: the Outcome, the roadmap, the `AGENTS.md` files and [course.md](../course.md).

## Changes from the proposal

- **`POST /api/search`** instead of `GET /api/search?q=…`, so that queries stay out of URLs and the access log.
- **IDs without scores.** The UI shows no scores, and the scores of different channels cannot be compared. The search also returns the `CatalogQuery` it applied.
- **The catalog search is a function, not a `VectorStore`** (4.4, [ADR-0012](../adr/0012-own-catalog-search-and-embeddings.md)).
- **`similarTo` names an item** instead of holding its ID, because the search bar has no item to point at.
- **Category and color filters are lists,** so that one query can name several of each.
- **No GIN index,** because the catalogs are small (4.2).
- **The duplicate threshold lives in the model catalog,** with its model and template version, instead of in a `DUPLICATE_SIMILARITY_THRESHOLD` setting that could drift from its calibration.
- **Our own embeddings client** instead of `OpenAIEmbeddings`, which drops OpenRouter's usage and cost (4.1, ADR-0012).
- **15 documents instead of about 30.** Each still has several sections, and each needs the author's review.
- **No debounce** in the capture review (4.8).
- **The analysis and the query embedding run in parallel,** so the vector channel embeds the raw query.
- **The duplicate pairs** match seed items with a fresh recognition of the Stage 2 photos, instead of two captures of one object.
- **The chunk ID holds the text hash and the embedding model,** so `knowledge_chunks` needs no hash or model column.

## Known limits

- The same queries tune and score the search, so its scores are optimistic. With about 30 queries, a held-out split would leave too few per class.
- The duplicate check compares descriptions, not photos, so it only warns (4.6).
- Until the backfill runs, an item whose embedding failed is missing from the vector channel and the duplicate check. Just after a save, its new embedding lags by one embedding request.
- A container is one level deep: "what is in my wardrobe" lists the suitcase, but not the travel adapter inside it.
- An ambiguous container or `similarTo` name takes the best name match, without asking. The Stage 5 assistant can ask instead.
- A wrong filter from the analysis, such as `blue` for a navy item, hides every item that it does not match. In step 12, `sports` for "cycling gear" hid the city bike and the bike helmet, which are `mobility` (4.9).
- The analysis of a query can differ from one search to the next. In step 14, `clothing` for "warm things for a cold winter day" hid four of its five items, which the eval run had found without a filter.
- *(On 2026-09-27, the analysis left the search, and with it the container, the name resolution and the filters, so the four limits above are gone. A listing query now gets the fused ranking, which pads its matches with items at any distance, until the Stage 5 `list_catalog` tool (4.4).)*
- The duplicate pairs are synthetic: one recognition round of two photos, by one model.
- The knowledge base's full-text channel needs every word of the question, so it matched only 10 of the 22 questions (4.5).
- The 22 knowledge-base questions tell neither the chunk settings nor the store's two sides apart, because the vector side alone ranks an expected section first for each of them (4.9).
- Search results in the UI are as fresh as the item list's cache, which every catalog write refreshes. *(Gone with the search bar on 2026-09-27.)*

## Acceptance criteria

- The agreed queries return relevant items from the correct catalog. Metrics, for example recall@5 and MRR, are reported per query class, for full-text only, vector only and hybrid.
- Items that were edited or deleted do not produce stale results, and a test covers this.
- The evaluation records expected matches, missed items and irrelevant results.
- The knowledge-base questions find their expected sections. Recall and MRR are reported for each chunking setting.
- The library is committed, and a second ingestion run changes nothing.
- The duplicate check reports precision and recall on the labeled pairs at the chosen threshold. The threshold is recorded with the embedding model and template version.
- The capture review no longer uses the word-overlap check.
- The feature can be demonstrated from `backend/` with the seed data and the committed library alone.
- `uv run ruff check`, `uv run ruff format --check` and `uv run pytest` pass. `npm run build`, `npm run lint` and the Playwright specs pass.
- No backend module imports `langgraph`, and the Ruff rule that forbids it is in place.
- `docs/architecture.md` covers the components, the search and RAG pipeline, the error scenarios, the eval results and the known limits.

## Outcome

Done on 2026-09-27, in the commit sequence above. Section 4.9 records the eval, and [docs/architecture.md](../architecture.md) describes the system with its results.

- **The local check:** a scripted browser run went through the whole stack, on a separate Compose project that it removed afterwards. It ran on the tree of the first merge into `main`, and its 19 requests cost $0.027.
  - The seed gave 56 items, each with its embedding. The ingestion added the library's 121 chunks in 2 requests, and a second run changed nothing and made no request.
  - Five queries of the four classes each ranked an expected item first, in 1.0 to 2.1 seconds: "Where is my Kindle?", "All my blue clothing", "What's in my toolbox?", "warm things for a cold winter day" and "Things similar to my Chelsea boots". The search bar's summary named what the analysis applied, such as "3 results · Clothing · blue".
  - For "warm things for a cold winter day", the analysis set `clothing`, which hid the beanie, the gloves, the scarf and the throw blanket (see Known limits).
  - Back from an item page, the list showed the same results without a new search. Clearing the search brought back the whole catalog.
  - A real recognition of `demo-clothing-01` found 37 items, and the review warned on 14 of them. Their 15 candidates were the 13 seed items that the golden labels pair with the photo's items, and, for a T-shirt, the seed's two black T-shirts, which no label pairs with it.
  - A saved item got its embedding, and a search found it by its name and by its description. After its deletion, the search no longer found it.
  - No request URL held a token or a query. No line of the backend log held a token, an `Authorization` header, a query or an item's text, and no request got a 5xx.
- **The other checks:** a fresh clone's `backend/` passed `uv sync`, `uv run ruff check`, `uv run ruff format --check` and `uv run pytest`, with 1,027 tests, without a `.env`. On the merge, `npm run build`, `npm run lint` and the 19 Playwright specs passed.
