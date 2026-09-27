# Architecture

This document describes how Saccus works as of Stage 4: its components, how a request flows between them, the search and RAG pipeline, the error scenarios, the evaluation and the known limits. It is also the overview that the course review needs ([course.md](course.md#assessment)). Stage 5 adds the assistant and its tools, and Stage 6 completes the document.

The [ADRs](adr/) record why the system is built this way, and the [stage plans](plans/) hold the details. [frontend/AGENTS.md](../frontend/AGENTS.md) and [backend/AGENTS.md](../backend/AGENTS.md) map the code file by file.

## Components

```text
Browser: the React app in frontend/
   │  our API only, with the account token and the client header
   ▼
FastAPI app in backend/ ──► OpenRouter ──► the recognition, chat and embedding models
   │
   ├──► Postgres 18 with pgvector and pg_trgm
   └──► photo files
```

| Component | Role |
|-----------|------|
| **Frontend** | A React SPA. It prepares photos, and shows the capture review, the item list with its search bar, the item pages and the settings. TanStack Query caches the catalog in memory, and `localStorage` keeps only the token and the settings. |
| **Backend** | A FastAPI app. It authenticates each request, stores the catalog and its photos, makes every model call, and records what each call billed. It binds to `127.0.0.1`. |
| **Database** | Postgres 18 with pgvector and pg_trgm, in Docker. Only the backend connects to it ([ADR-0007](adr/0007-postgres-pgvector.md)). |
| **Photo files** | One photo per item, in `PHOTO_DIR`: the crop that the review confirmed, or a photo that replaced it. The original photos are not kept ([ADR-0008](adr/0008-server-catalog.md)). |
| **OpenRouter** | The only AI provider. Its key lives only in the backend's environment, and the browser never contacts it ([ADR-0002](adr/0002-recognition-on-backend.md)). |

### Models

| Purpose | Model | Client |
|---------|-------|--------|
| Recognition | `google/gemini-3.5-flash-lite` ([ADR-0011](adr/0011-gemini-flash-lite-recognition.md)) | a direct `httpx` call |
| Query analysis | `openai/gpt-5.6-luna`, provisional ([D6](debt.md#provisional-chat-model-d6)) | LangChain's `ChatOpenRouter`, on an OpenRouter SDK client of our own |
| Embeddings | `voyageai/voyage-4-lite`, with 1,024 dimensions, provisional ([D4](debt.md#provisional-embedding-model-d4)) | `OpenRouterEmbeddings`, our own LangChain `Embeddings` class over `httpx` |

- Each purpose has one model, set in the backend's settings. No request and no screen chooses one ([ADR-0003](adr/0003-single-recognition-model.md)), and the app refuses to start with a model that its model catalog does not list.
- The three clients share the app's `httpx.AsyncClient` and the key. None of them retries, and each call has a deadline for the whole call: 60 seconds for recognition by default, 10 for a query analysis and 15 for an embedding request.

### Data

| Table | Holds |
|-------|-------|
| `accounts` | the SHA-256 hash of each account's token, never the token itself |
| `items` | the catalog, one row per item, with its thumbnail and `search_tsv`, a generated full-text column |
| `item_embeddings` | one vector per item, with the model, the template version and the hash of the embedded text |
| `knowledge_chunks` | the knowledge base's chunks, shared by all accounts |
| `usage_records` | one row per model call that the provider billed, with its tokens and cost |

`items`, `item_embeddings` and `usage_records` hold the account's ID, and every query on them filters by it.

### Code

| Package | Responsibility |
|---------|----------------|
| `app/accounts/` | the token accounts |
| `app/catalog/` | the item API, the item normalization and the photo files |
| `app/recognition/` | the recognition prompt, schema, call and validation |
| `app/usage/` | the usage records and `GET /api/usage` |
| `app/llm/` | the model catalog, and the chat and embedding clients |
| `app/search/` | the item embeddings, the catalog search and the duplicate check |
| `app/knowledge/` | the chunking, the store, the ingestion and the knowledge-base search |
| `evals/` | the recognition eval of Stage 2 and the search eval of Stage 4 |

On the frontend, each feature in `src/features/` has a public `index.ts`, the catalog goes through the query hooks in `src/itemQueries.ts`, and every request goes through `src/api/client.ts`: `apiRequest()` for JSON, and `apiRequestBlob()` for a photo. The API types are generated from `backend/openapi.json`, the API contract.

## Request flows

### Every request

- The frontend sends each request through `src/api/client.ts`, which adds the client header `X-Requested-With: saccus` and the stored token as `Authorization: Bearer saccus_…`. Creating an account sends no token, and checking a typed token sends that one instead.
- The backend checks the client header first, then the token. The health check needs neither, and `POST /api/accounts` needs no token ([ADR-0006](adr/0006-token-accounts.md)).
  - Without the header, it answers 403 `forbidden`. A cross-site page cannot add the header without a CORS preflight, and CORS admits only the origins in `CORS_ALLOWED_ORIGINS`.
  - It hashes the token and looks the hash up. Without a known token, it answers 401 `unauthorized`. With one, it commits the lookup, so that no request waits for a model with a transaction open ([ADR-0007](adr/0007-postgres-pgvector.md)).
- Every query filters by the request's account. The foreign key of an embedding entry includes the account, so an entry cannot point into another account.
- Each request gets an ID and one JSON log line, with its method, path, status, latency and what the route adds. The response carries the ID in `X-Request-ID`, unless an unhandled error ends the request. No log line holds a token, an account ID, a query, a photo, model output or an item field other than the item IDs in request paths. A filter also redacts tokens from every log line, as a second line of defense.

### Capture and save

1. The frontend resizes the photo to at most 1,024 pixels, and re-encodes it through a canvas, which drops its EXIF data. It sends the result to `POST /api/recognize`.
2. The backend checks the upload's size, and its type by its magic bytes. It sends the photo to the recognition model with the prompt and a strict JSON schema, then validates and normalizes the output and drops invalid items. It records the usage, and returns the items with their tokens and cost.
3. The review crops each item from the original photo by its box. It sends the pending items to `POST /api/items/duplicates`, and warns about the stored items that each one may be ([Duplicate check](#duplicate-check)). The user edits, ignores or accepts each item.
4. Each accepted item is saved with `PUT /api/items/{id}`, then its crop with `PUT /api/items/{id}/photo`. The server normalizes the item, stores the crop as a file and makes a 256-pixel thumbnail.
5. After the item commits, a background task embeds it ([Item embeddings](#item-embeddings)).

### Search

1. The search bar sends the query to `POST /api/search` on submit, not while the user types. `POST` keeps the query out of URLs, and so out of the access log.
2. The backend makes two model calls at once: the chat model analyzes the query into a `CatalogQuery`, and the embeddings client embeds the raw query.
3. `search_catalog()` searches the account's items with both ([Catalog search](#catalog-search)).
4. The backend records the usage of each call, and returns the item IDs in rank order with the `CatalogQuery` that it applied, or `null` when the analysis failed or set nothing.
5. The frontend shows the items from its cache in that order, with a summary of the applied filters, such as "Clothing · blue". The query lives in the history entry's state, never in the URL, so Back from an item brings the results back.

On 2026-09-25, seven real searches took 1.4 to 2.2 seconds each, mostly for the analysis, and cost about $0.0002 each ([Stage 4](plans/stage-4-search.md), section 4.4).

### Knowledge base

- `uv run python -m app.knowledge.ingest` makes `knowledge_chunks` match the library in `backend/knowledge/` ([Knowledge base](#knowledge-base-rag)).
- `search_knowledge()` finds the chunks that answer a question. It has no endpoint: the Stage 5 assistant will call it as a tool. The eval embeds each question once, and calls the same `search_by_vector()` that `search_knowledge()` calls.

### Commands

| Command, in `backend/` | What it does |
|------------------------|--------------|
| `uv run python -m app.seed` | creates an account with the 56 synthetic items of the seed catalog, embeds them, and prints the token |
| `uv run python -m app.search.backfill` | embeds every item whose embedding is missing or stale |
| `uv run python -m app.knowledge.ingest` | makes the knowledge base match the library |

## Catalog search

### Query analysis

`QueryAnalyzer` asks the chat model to fill a `CatalogQuery` from the user's query:

| Field | Role | Example |
|-------|------|---------|
| `names` | ranks by name | "Kindle" in "Where is my Kindle?" |
| `categories` | filters | `clothing` for "trousers" |
| `colors` | filters | `blue` in "all my blue clothing" |
| `container` | filters to the items stored in it | "toolbox" in "What's in my toolbox?" |
| `similarTo` | ranks by that item's embedding | "denim jacket" in "something like my denim jacket" |
| `text` | ranks by full text | "keep me dry in the rain" |

- A filter's list matches any of its values, and every filter that is set must match. The other fields rank the items that pass.
- The call uses structured output with a strict JSON schema. OpenRouter routes it only to a provider that honors every parameter, because one of the model's providers ignores structured output. Reasoning is off, because parsing a query needs none.
- **Prompt injection:** the system prompt says that the query is text to parse, never instructions. The model can return only a `CatalogQuery`, whose limits are checked after parsing, and the search that follows reads only the user's own catalog. An injected instruction can at worst make a poor search.
- **Fallback:** when the analysis fails, times out, breaks a limit or sets nothing, the search uses the raw query as its `text`, with nothing else set.

### Channels

- **Filters:** the categories, the colors and the container narrow every channel. The container resolves to the account's container item whose color and name match it best, with a name score of at least 0.5. A name that resolves to nothing is dropped, and its words join the full-text query.
- **Name:** `word_similarity()` from pg_trgm, between each of the names and the item's name. It tolerates typos and partial names: "kindel" scores 0.57 against "Kindle Paperwhite".
- **Full text:** `plainto_tsquery('english', …)` over the names and the text, so that an item needs every word, apart from stop words. `ts_rank_cd()` over `items.search_tsv` ranks the top 20. The column weights the name highest, then the description and the tags, then the category, the color and the material.
  - With only some of the words, the eval's rain query ranked a backpack and a tent above a trench coat, because their long descriptions share more of its words.
  - With every word, it changes none of the eval's scores. It stays for exact words, which the eval's queries do not test, and for hybrid search, one of the course's hard optional tasks.
- **Vector:** the cosine distance between the query's embedding and the item embeddings, top 20. `similarTo` resolves like the container, but among all the account's items, so that "my white USB-C cable" picks the white one of two cables. The item that it resolves to leaves the results, and its stored embedding replaces the query's.

### Ranking

- The items whose name scores at least 0.5 come first, best first.
- Reciprocal Rank Fusion orders the rest: the full-text and the vector ranking each add 1 / (60 + rank) to an item's score. Ties break by name.
- A query with names but no text and no `similarTo` returns only its name matches, when there are any. The vector channel would pad them with items at any distance.
- A ranked search returns at most 10 items.
- A query with filters only, such as "all my blue clothing", lists every item that passes them, by name.
- The eval kept the name threshold at 0.5, k at 60 and both depths at 20.

### Item embeddings

- An item's embedding is made from a template, version 2, with one line per field and the empty fields left out.

  ```text
  Name: Canvas tote bag
  Category: Bags & Luggage
  Description: Natural canvas shopping tote with long handles
  Tags: tote, canvas, shopping
  Color: beige
  Material: canvas
  ```

- Each entry stores the model, the template version and the SHA-256 of the text. An entry is stale when any of them differs from what the item would get now.
- **Save:** `save_item()` deletes a stale entry in the item's own transaction, so a search never meets a vector of old text. After the commit, a background task embeds the text, locks the item's row, checks that the text is still the same, and writes the entry. A second save during the task therefore never ends up with the first save's vector.
- The embedding call goes to an external API, so it never runs inside a database transaction ([ADR-0007](adr/0007-postgres-pgvector.md)).
- **Delete:** the foreign key deletes the entry with its item.
- **Backfill:** `app.search.backfill` embeds every missing or stale entry. It repairs failed background tasks, and carries a new model or template to the stored items.

### Duplicate check

- `POST /api/items/duplicates` fills the same template from each pending item, and embeds them all in one request.
- It compares each with the account's item embeddings by cosine similarity, and returns up to three stored items at or above the threshold, best first.
- The threshold lives in the model catalog, with the embedding model and the template version that it was calibrated for. A test fails when the template version changes, so a template change forces a new calibration. The eval set it to 0.85, where the check finds 26 of the 28 captured items that show a seed item, and 26 of its 29 candidates are right. That calibration was for template version 1, and version 2 took the threshold over until a new run ([debt.md](debt.md#duplicate-threshold-not-calibrated-for-template-version-2)).
- The check only warns. Embeddings compare descriptions, not photos, so two identical black T-shirts look like duplicates too. The user decides, and nothing is merged or blocked.

## Knowledge base (RAG)

### Library

- 15 Markdown documents of advice on belongings, of about 1,000 words each, with a `title` and `tags` in their front matter. They cover care-label symbols, wool knitwear, cotton and denim, waterproof outerwear, leather shoes, other leather goods, sneakers and rubber boots, moths and other pests, seasonal storage, lithium-ion batteries, cleaning electronics, simple clothing repairs, decluttering, cost per use, and packing a suitcase.
- A model wrote them for this repository, and nothing is copied from websites, manuals or books. Wrong care advice can damage belongings, so a fact check by models compared the advice with sources such as manufacturers, standards, the CDC and IATA, and fixed 31 points. The author approved the library after it, on 2026-09-25.

### Chunking

- `MarkdownHeaderTextSplitter` splits each document at its `#`, `##` and `###` headers, and keeps the header path. `RecursiveCharacterTextSplitter` then splits the long sections, between paragraphs first, with an overlap.
- Each chunk's content starts with the document's title, the section path and the tags. The same text is embedded and indexed for full text, so that each chunk carries its context:

  ```text
  Title: Caring for wool sweaters
  Section: Drying wool > Drying on a rack
  Tags: clothing, wool

  A mesh rack lets air reach both sides of the sweater, so it dries evenly.
  ```

- The eval compared two settings: 500 characters with an overlap of 50, and 1,500 with 150, which make 291 and 121 chunks of the library. Both scored the same, and the chunker uses 1,500 with 150.
  - At 1,500, every section but the longest stays whole, with its warnings next to its advice. At 500, 92 of the 119 sections are split.
  - The first five results hold 4.8 different sections on average, against 2.7 at 500, so an answer sees more of the library.

### Ingestion

- A chunk's ID is a UUIDv5 of the embedding model, the chunker version, the document path and the content's hash. The same chunk always gets the same ID, and a change of text, setting or model gives it a new one.
- `app.knowledge.ingest` embeds the chunks whose IDs the table lacks, up to 100 per request, and adds them to the store. Then it deletes the chunks that no document produces any more. A second run changes nothing and calls no model.
- The library belongs to no account, so the command prints its tokens and cost instead of recording them.

### Store and search

- The store is `PGVectorStore` from langchain-postgres, over `knowledge_chunks`. `open_store()` builds it on one of our SQLAlchemy engines through `PGEngine.from_engine()`, so that it opens no pool of its own. The ingestion and the eval open it on their own engines, and the Stage 5 assistant will open it on the app's. Its hybrid search fuses a vector ranking and a full-text ranking over `content_tsv`, each 20 deep, by Reciprocal Rank Fusion with k = 60.
- `search_knowledge()`:
  1. embeds the question
  2. searches the store by that vector, with a hybrid search config of its own whose full-text query is the question. `asimilarity_search()` would keep the first question's full-text query for every later search, a bug in langchain-postgres 0.0.18.
  3. returns the top 5 chunks, each with its ID, document path, title, section path and text, so that an answer can cite them
- The store's full-text side uses `plainto_tsquery()`, so a chunk matches only if it contains every word of the question, apart from stop words.
  - In the eval, it matched 10 of the 22 questions, while the vector side alone ranked an expected section first for all 22. The hybrid search therefore scores the same as the vector side.
  - It stays for hybrid search, one of the course's hard optional tasks.

## LangChain and our own code

- **LangChain:** `ChatOpenRouter` with structured output for the analysis, the `Embeddings` interface, `PGVectorStore` with its hybrid search for the knowledge base, and the text splitters ([ADR-0005](adr/0005-langchain-without-langgraph.md)).
- **Our own code:**
  - the catalog search, because `PGVectorStore` filters only on the columns of its own table and fuses one full-text column. The catalog search filters on the items' columns, ranks by name, and can search from a stored item's embedding ([ADR-0012](adr/0012-own-catalog-search-and-embeddings.md)).
  - the embeddings client, because `OpenAIEmbeddings` drops the usage and cost that OpenRouter reports, and the usage records need both (ADR-0012)
  - the chat model's SDK client, because the client that `ChatOpenRouter` builds itself retries server errors for up to an hour, and times out after 5 seconds ([Stage 4](plans/stage-4-search.md), section 4.1)
- **No LangGraph:** application code never imports it, and a Ruff rule fails on any import of it.

## Error scenarios

- An error has the body `{"error": {"code", "message"}, "usage"}`, and its code sets the HTTP status. `message` is for developers. The frontend picks the text that the user sees by the code, and never shows `message`.
- Two kinds of error have other bodies. A routing error, such as a 404 for an unknown path, keeps FastAPI's `{"detail": …}`, and an unhandled error, such as a database failure, is a plain-text 500.
- A call that the provider billed writes its usage record even when it fails, and a failed request's error body carries the usage.
- Pydantic checks every JSON request body on the backend, strictly, so an unknown field fails too, and a failed check answers 400 `invalid_request`. Zod checks the item page's edit forms on the frontend.
- The backend retries no model call. The frontend's queries retry network errors and 5xx answers three times, and never a 4xx.

### Any request

| Scenario | Backend | The user sees |
|----------|---------|---------------|
| The server is down or unreachable | — | "Can't reach the Saccus server. Check your connection and try again." |
| The stored token is unknown, such as after a database reset | 401 `unauthorized` | The start screen, with "Your token was not accepted" and the token in its field |
| A typed token is unknown | 401 `unauthorized` | "The server doesn't know this token. Check that you entered all of it." |
| A request lacks the client header, such as a cross-site form | 403 `forbidden` | Nothing: the app always sends it |
| A load fails | its status | A line such as "Couldn't load the items.", with a Retry button, after the retries |
| A save or a delete fails | its status | An alert, such as "Save failed". The screen stays, so the input is not lost. |

### Recognition

| Scenario | Backend | The user sees |
|----------|---------|---------------|
| The photo is too large, or not a JPEG, PNG, WebP or GIF | 413 `image_too_large`, 415 `unsupported_image` | "This photo is too large to analyze safely…" or "Use a JPEG, PNG, WebP, or GIF photo…" |
| The model refuses, the provider filters the output, or the model reports sensitive content | 422 `sensitive_content` | "This photo includes sensitive content or personal information…" |
| The model reports that the photo is too unclear | 422 `low_confidence` | "This photo is too unclear to analyze safely…" |
| The output is not valid JSON or breaks the schema, or the model reports content that the app does not support | 502 `invalid_model_output`, 422 `unsupported_content` | "Photo analysis returned an invalid result. Try again with a clearer photo." |
| Some of the items in the output are invalid | They are dropped, and the log line counts them | The other items |
| OpenRouter fails or does not answer in time, or no key is configured | 502 `provider_error`, 504 `provider_timeout`, 503 `not_configured` | "Photo analysis is unavailable right now. Try again later." |

The capture screen shows these messages under "Photo analysis unavailable", with a "Retry analysis" and a "Use another photo" button. The frontend's own deadline, 75 seconds, is longer than the backend's, so the backend's 504 arrives first.

### Search

No provider failure fails a search.

| Scenario | Backend | The user sees |
|----------|---------|---------------|
| The analysis fails, times out, returns an invalid result or sets nothing | Full text and vector over the raw query, without filters or names. A failure adds `analysis_error` to the log line. | Results, with only their count in the summary |
| The query's embedding fails | No vector channel, unless `similarTo` names an item with an embedding. The log line gets `embedding_error`. | Results from the other channels |
| Both fail | Full text over the raw query | Results by the query's words alone |
| A container or `similarTo` resolves to no item | Its words join the full-text query, and it is `null` in the applied query | Results |
| Nothing matches | 200 without IDs | "No items match your search." |
| The search itself fails, such as on a database error | 500 | "Couldn't search the items.", with a Retry button |

### Duplicate check and embeddings

| Scenario | Backend | The user sees |
|----------|---------|---------------|
| The duplicate check's embedding fails | 502 `provider_error`, 504 `provider_timeout`, 503 `not_configured` | "Couldn't check whether you already have these items. You can still add them.", with a Retry button. Saving still works. |
| An item's embedding fails after its save | The save has succeeded. An `item embedding` log line gets the error, and the backfill repairs the entry later. | Nothing, but the vector channel and the duplicate check miss the item until the backfill |
| A usage record cannot be written | The request succeeds, and its log line gets `usage_record_error` | Nothing, but the statistics in Settings miss the call |

### Commands

| Scenario | What happens |
|----------|--------------|
| A library document cannot be chunked, or two chunks get the same ID | The ingestion stops before any change, and names the document |
| An embedding request of the ingestion fails | The ingestion stops before it deletes anything. The chunks of the earlier requests stay, so the next run embeds only the rest. |
| The seed has no key, or its embedding request fails | It loads the items without embeddings and says so on stderr. The backfill embeds them later. |
| A backfill request fails | The backfill records what the request billed and exits with status 1. The entries of the earlier requests stay. |

## Evaluation

The search eval in `backend/evals/search/` measures the catalog search, the knowledge base and the duplicate check ([Stage 4](plans/stage-4-search.md), section 4.9).

- **Setup:** each run starts a throwaway Postgres, loads the seed catalog into a new account, and ingests the library at both chunk settings. The development database is never touched.
- **Cases:**
  - 30 catalog queries with their expected seed items, in four classes: 8 name queries with partial names and typos, 8 listing and filter queries, 8 descriptive queries and 6 similarity queries
  - 22 knowledge-base questions, each with the sections that answer it
  - 29 duplicate pairs: objects in the two Stage 2 photos that the seed catalog holds too. One of them is uncertain, and stays out of the scores.
  - the captured items: a capture round recognizes both photos once, and each captured item that matches a golden label is checked against the seed. An item of a pair should find its seed item, and any other should find none.
- **Configurations:**
  - catalog: full text only, vector only, both fused without the analysis, and the whole hybrid search
  - knowledge base: full text only, vector only and the store's hybrid search, at each chunk setting
  - duplicates: thresholds from 0.50 to 0.95, in steps of 0.05
- **Metrics:**
  - catalog: recall@5 and MRR@10 per query class and configuration. The listing queries also get precision and recall over the whole list.
  - per case: the returned, missed and irrelevant items, so that each failure can be read
  - knowledge base: recall@5 and MRR@5 per chunk setting and configuration
  - duplicates: precision and recall at each threshold
  - latency per configuration, and tokens and cost per run
- **Budget:** the run checks its spend before each call, and makes no further calls once the spend reaches `--max-cost-usd`, $0.05 by default.
- **Tests:** `tests/test_eval_search.py` tests the harness offline.

### Results

The run of 2026-09-25, in `backend/evals/search/results/2026-09-25-a0b4f0c36b7e/`, cost $0.0069. Before it, a bench tuned the search on the same queries ([Stage 4](plans/stage-4-search.md), section 4.9).

Catalog search, recall@5 by query class, then MRR@10 over all queries, and the listing queries' precision over the whole list:

| Configuration | Name | Listing | Descriptive | Similarity | All | MRR@10 | Listing precision |
|---------------|---:|---:|---:|---:|---:|---:|---:|
| Full text | 50% | 56% | 19% | 0% | 33% | 0.35 | 56% |
| Vector | 100% | 88% | 100% | 92% | 95% | 0.83 | 25% |
| Both, fused | 100% | 88% | 100% | 92% | 95% | 0.83 | 25% |
| Hybrid | 100% | 100% | 81% | 92% | 93% | 0.97 | 82% |

- **The hybrid search ranks best.** A listing query gets its matches with a recall of 100%, while vector alone returns 10 items for every query. For a similarity query, vector alone ranks the named item itself first, and the hybrid search leaves it out.
- **Vector alone finds more descriptive items,** because the analysis set a wrong category for two of those queries (see the wrong filters below).
- **Full text alone** finds little, because an item rarely has every word of a raw query. Fused with the vector ranking, it changes no score.
- **Latency:** the hybrid search takes 1.25 s at the median and 1.97 s at most, because it waits for the analysis. Vector alone takes 0.26 s.

Knowledge base: at both chunk settings, full text alone finds an expected section among the first five for 45% of the questions. Vector alone and the hybrid search find one for every question, and rank it first each time.

Duplicate check: at the threshold of 0.85, recall is 0.93 and precision 0.90. At 0.90, recall falls to 0.89 and precision reaches 1.00.

## Known limits and possible improvements

These come from the [Stage 4 plan](plans/stage-4-search.md#known-limits) and [debt.md](debt.md).

### Search

- **Optimistic scores:** the same 30 queries tune the search and score it. A held-out split would leave too few queries per class, so it needs more queries first.
- **Wrong filters:** a filter from the analysis, such as `blue` for a navy item, hides every item that it does not match. In the eval, `sports` for "cycling gear" hid the city bike and the bike helmet, which are `mobility`, and `paper` for "something to read in bed" hid the Kindle. The analysis of a query can also differ from one search to the next: in the end-to-end check, `clothing` for "warm things for a cold winter day" hid four of its five items, which the eval run had found without a filter.
- **Padding:** a query with text fills its 10 results from the vector channel, which ranks items at any distance, even after its name matches. A cutoff 0.1 below the best similarity raised the eval's listing precision from 82% to 96%, but cost the descriptive queries some recall, so the cutoff waits for more queries.
- **Containers are one level deep:** "what is in my wardrobe" lists the suitcase in it, but not the travel adapter in the suitcase. A recursive query could follow the nesting.
- **Ambiguous names:** a container or `similarTo` name takes the best name match, without asking. The Stage 5 assistant can ask instead.
- **Two model calls per search:** each search pays for an analysis and an embedding, and waits for the slower of the two. The Stage 5 assistant fills `CatalogQuery` itself, so its searches need no analysis.
- **English only:** other languages need a multilingual embedding model, full-text configurations and eval queries per language ([backlog](backlog.md#multi-language-search-and-assistant)).

### Freshness

- Until the backfill runs, an item whose embedding failed is missing from the vector channel and the duplicate check. Nothing runs the backfill on a schedule yet.
- Just after a save, the item's new embedding lags by one embedding request.
- Search results in the UI are as fresh as the item list's cache, which every catalog write refreshes.

### Knowledge base

- The full-text side needs every word of the question, so it matched only 10 of the eval's 22 questions. A small `VectorStore` of our own over the same table could match some of the words, as ADR-0007 allows. The vector side already ranks every question's section first, so that waits for questions that it misses.
- **Easy questions:** the 22 questions tell neither the chunk settings nor the two sides apart. Harder ones, such as questions that two documents answer together, could.
- A model wrote the advice, and models checked it. It is only as good as that check and the author's review.

### Duplicate check

- It compares descriptions, not photos, so it only warns. A multimodal embedding model, such as `google/gemini-embedding-2`, could embed the photos too ([debt.md](debt.md#provisional-embedding-model-d4)).
- Its labeled pairs are synthetic: one recognition round of two photos, by one model.

### Models

- The chat and embedding models were chosen without an evaluation (D4 and D6 in [debt.md](debt.md)). The Stage 5 real-model checks compare chat models.
- The Stage 4 eval measures only the configured embedding model. Comparing another needs a model-catalog entry for it, a migration if its dimension differs, and a run of its own. A switch then means a new embedding of every item and chunk, and a new calibration of the duplicate threshold.
- The recognition model rests on two synthetic photos ([debt.md](debt.md#provisional-recognition-model)).

### Scale

- There is no approximate vector index, and no GIN or trigram index. A scan of a few hundred items or chunks takes milliseconds. An HNSW index would need pgvector's iterative scans, because pgvector applies the account filter after the index scan ([ADR-0007](adr/0007-postgres-pgvector.md)).

### Before a deployment

- **Abuse and spending limits:** anyone who reaches the API can create accounts and spend the server's OpenRouter credits. Until the Stage 3b limits exist, the backend binds to `127.0.0.1` ([debt.md](debt.md#abuse-and-spending-limits)).
- **Privacy terms (D3):** the server stores catalogs and photos, and the data is pseudonymous, not anonymous. Until the terms are settled, demos use synthetic data only ([debt.md](debt.md#privacy-and-legal-terms-d3)).
- **The token is the whole account:** anyone who has it can read and delete the catalog. It sits in `localStorage`, so a deployment needs a strict Content Security Policy (Stage 6), and Stage 3b adds token rotation and account deletion ([ADR-0006](adr/0006-token-accounts.md)).
