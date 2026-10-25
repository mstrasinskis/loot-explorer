# Plan: the data sealed at rest

The steps that build [ADR-0028](adr/0028-encryption-at-rest.md): every account's data sealed with a key that only its token opens, the functions and the vectors inside the item, the searches in numpy, and the data that exists deleted. This plan leaves the repository when its last step is done, and the ADR, [architecture.md](architecture.md) and [security-review.md](security-review.md) then describe the result.

## Rules for every step

- **Each step leaves a working app:** the tests, `ruff check` and `ruff format --check` pass, and the step is one or more commits on the branch `encryption-at-rest`.
- **One migration.** The branch replaced the migrations with one, which creates the schema as the branch leaves it. A step that changes the schema changes that migration rather than adding one, because no database runs it before step 7. No data is migrated ([ADR-0028](adr/0028-encryption-at-rest.md#decision)): a database that exists is recreated, as step 7 says.
- **The API does not change.** `openapi.json` is exported after each step and must not differ. The frontend does not change.
- **Neither a key nor a token reaches a log line, an error, a response, a test fixture or a commit.** The tests make their tokens at runtime.
- **No paid run.** The steps call no model. The smoke checks, the evals and the ingestion are the author's, in step 7.

## Step 0: the MCP server removed

Done: the MCP server was removed on a branch of its own, which this branch merged after step 1. It was one reader of the catalog fewer to convert.

## Step 1: the account key

Done.


- **`app/crypto.py`:**
  - The token key: HKDF-SHA256 of the token, the account's ID as the salt, `minifull token key v1` as the info.
  - The account key: 32 random bytes, wrapped and unwrapped by the token key.
  - `seal()` and `unseal()` of bytes, and of JSON, under associated data that name the table, the column and the row. The format: a version byte, a 96-bit nonce, the ciphertext and the tag.
- **`accounts.wrapped_key`,** not null.
- **`create_account()`** makes the account key and stores it wrapped.
- **The request's key:** a dependency, `AccountKey`, unwraps the account key with the request's token, once per request. A key that does not unwrap gets 401, as an unknown token does.
- **The tests:** a round trip; a value that does not open under another key, another row's associated data, a changed byte or an unknown version; a wrapped key that opens with its token and with no other; a new account's key; and known answers of the derivation and the seal, which WebCrypto reproduces.
- **`cryptography`** becomes a direct dependency.

## Step 2: the vectors inside the item

Done. The functions stay rows of `item_functions` until step 3 folds them into the payload, so this step changed the vectors alone.

- **The schema:**
  - `items.embedding` and `items.function_embeddings`, sealed and deferred: the item's embedding, with the hash of its text and the template's version, and each function's embedding by the function's text, as 8-bit integers behind a JSON header, a column each, as [the size of the vectors](#the-size-of-the-vectors) decided.
  - `items.embedding_model`, open, the model that made the vectors, so that the vectors of another model are stale without being opened.
  - `item_embeddings` dropped, and the embedding and its model on `item_functions`.
- **`app/search/vectors.py`:** the seal of an item's vectors under the account's key and the item's row, the state of an item that a writer reads under its row lock, and an account's vectors of one model, opened as matrices of unit rows.
- **The writers:** `save_item()` drops the stale vectors in its own transaction; the background embeddings, the refresh of the functions, the backfill and the seed lock the item's row, fit its vectors to its text and its functions as they are then, and seal them back, with the request's key in their closure.
- **The searches** read the account's vectors once and compare them in numpy, with the same measures, thresholds and ties: the catalog search, the duplicate check, the items near a Before you buy thing, and the replacements of decluttering, one product of two matrices instead of a query per function. A zero vector, whose cosine distance is NaN, sorts after every other, as it did in Postgres.
- **`app.search.backfill`** embeds one account, whose token it reads from stdin, never from its arguments: at a prompt in a terminal, or the first line of a pipe. The seed embeds its account with the key it made.
- **`numpy`** became a direct dependency.
- **The tests** of the searches kept their expectations, and `tests/test_search_vectors.py` tests the seal of the vectors: a round trip, vectors that open only with their key in their row, and a row that holds none of the functions' texts.

## The size of the vectors

Done.

- **Two columns:** the items' embeddings in `items.embedding`, which the catalog search, the duplicate check and Before you buy open, and the functions' in `items.function_embeddings`, which only decluttering opens.
- **8-bit integers,** 1,024 dimensions, as `quantize()` of `app/search/vectors.py` makes them: on the seed, the [vectors eval](testing.md#vectors-eval) found that they changed no search's items, while 512 and 256 dimensions changed some first results, candidates and replacements. The thresholds stay.
- **At 1,000 items with three functions each,** a search by the item opens 1 MB instead of 16, and decluttering 3 MB. Supabase's Free plan counts that traffic in its 5 GB of egress a month.
- **Kept out:** the function vectors stay sealed, because short phrases embedded by a model whose name the row shows fall to a dictionary of candidate phrases; one vector for all of an item's functions would lose the coverage that the shortlist ranks by; and the similarities computed ahead would move the reading to every save.

## Step 3: the item sealed

Done.

- **`items.payload`,** sealed as JSON under the item's row: the name, the colors, the category, the purchase date, the price, the upkeep, the days between uses, whether it is a container, and the functions, each with its text, its source, its time and the hash of the text that the refresh read. The columns of those fields went, and `item_functions` with them. The links, the times, the number and the photo's file stay open.
- **`items.thumbnail`** sealed in place, and **`notes.text`** sealed under the note's row.
- **`app/catalog/content.py`:** the seal and the opening of the payload, the thumbnail and a note's text, and `open_item()`, which opens an item's row with its notes once, as an `OpenItem` with the fields that its columns had. The catalog's service, the item routes, the assistant's tools, the decluttering run, its sessions and its trials, Before you buy, the profile, the refresh of the functions, the vectors' writers and the seed read through it.
- **`merge_functions()`** of `app/catalog/functions.py` merges a save's or the refresh's functions with the stored ones, with the same rules, and the caller seals the result into the payload.
- **The queries over the content run in Python:** the filters and the order of the assistant's `list_catalog`, by the name whatever its case, then the ID, and the groups and sums of `summarize_items`. A note written outside a save, by a decluttering session or a trial's need, bumps the item's edit time with an `UPDATE` of its open column, through `mark_edited()` of the catalog's service.
- **The tests** kept their expectations: `tests/test_catalog_content.py` tests the seal of the payload and the thumbnail, a round trip and a value that opens only with its key in its row and column, and rows that hold none of the item's text; `tests/test_catalog_notes.py` a note's text; and `tests/test_catalog_functions.py` the merge, without the database.
- **`backend/AGENTS.md`:** a new field of the item goes into the payload, under its name, with a default for the payloads sealed before it.

## Step 4: the sessions, the trials and the conversation sealed

Done.

- **`decluttering_sessions`:** the target and the turns, sealed as JSON under the session's row. The item, the status, the outcome and the times stay open.
- **`trials`:** the substitutes, sealed under the trial's row. The item, the session, the dates and the outcome stay open.
- **`before_you_buy_sessions`:** the thing and the turns, sealed as JSON, and the thumbnail, sealed in place, under the session's row. The IDs of the items near the thing, the status, the outcome and the times stay open.
- **`assistant_messages`:** the person's message and the answer, sealed as JSON under the exchange's row. `storable_json()` still replaces a NUL character or a lone surrogate with U+FFFD, because the conversation's `GET` could not write them.
- **The readers and writers** of these columns open and seal them, with the key that the routes hand them: `open_target()` and `open_messages()` of the decluttering sessions, `open_substitutes()` of the trials, `open_thing()` and `open_messages()` of Before you buy, and `Exchange`, an exchange opened, of the conversation. Nothing else changes, and the API is the same.
- **The baseline migration** has these columns as bytes.
- **The tests** kept their expectations, read the rows through the same openers, and check that each table's rows hold none of the text they seal.

## Step 5: the photos sealed

Done.

- **The photo store seals the bytes it writes and opens the bytes it reads,** under the photo's path in the store, `photo_place()`, the account's ID and the file name, for both stores, the directory and Supabase Storage, which gets `application/octet-stream`. The name keeps the extension of the photo's type, and `items.photo_type` the type.
- **`GET /api/items/{id}/photo`** returns the opened photo with its stored type, as before. The opening happens on the server: the cache of the pictures in the browser, which could open them there too, waits in the [backlog](backlog.md#the-catalogs-pictures-loaded-once-per-device).
- **[deployment.md](deployment.md):** the bucket allows only `application/octet-stream` and takes 9 MB, because a sealed photo is 29 bytes longer than the API's cap of 8 MiB, and a recreated database checks those settings.
- **The tests** kept their expectations, and open the files and the objects with the account's key: `tests/test_photos.py` checks that a stored photo holds no image and opens only with its account's key under its own name, and `tests/test_supabase_photos.py` that the bucket gets sealed bytes as `application/octet-stream`.

## Step 6: the documents

- **[architecture.md](architecture.md):** the data, the keys, the searches in numpy, the diagrams of the tables, and the known limits.
- **The docstring of `DELETE /api/accounts/me`,** which still names the embedding entries, with `openapi.json` and the frontend's types.
- **[ADR-0022](adr/0022-item-functions.md) and the [backlog](backlog.md):** the functions' vectors inside the item, and the note embeddings beside the item's vectors instead of a table.
- **[security-review.md](security-review.md):** the breach of the database as a trust boundary, what it reads and what it does not, and the open findings it changes.
- **[deployment.md](deployment.md):** the backups, the backfill with a token, and what psql shows.
- **[testing.md](testing.md):** the tests of the keys and of the searches.
- **The `AGENTS.md` files, the root [README.md](../README.md) and the [backlog](backlog.md):** the scheduled backfill and the HNSW index go, and the cached matrix of vectors joins the backlog.
- **The help, `backend/knowledge/help/`:** that a lost token loses the catalog for good, since no one can read it.
- **This plan leaves the repository,** and [roadmap.md](roadmap.md) and [README.md](README.md) stop naming it.

## Step 7: the author's steps

- **Merging and pushing** the branch.
- **The local database:** recreated, with its photos, as the [backend README](../backend/README.md#database) says, then the ingestion and `uv run python -m app.seed` for a new demo account.
- **The paid runs:** the smoke checks, and the recognition and privacy evals if wanted.
- **The cloud:** recreated, with the bucket emptied and its settings checked, before a manual deploy of the API, as [deployment.md](deployment.md#recreating-the-database) says, then a new seed. Supabase's backups older than the reset keep the plaintext until they expire.
