# ADR-0028: The account's data is sealed at rest with a key that only its credentials open

**Status:** Accepted · 2026-10-25 · Updated 2026-11-20

## Context

- **A breach of the database reads everything.** Every item, note, function, embedding, session, trial, conversation, thumbnail and photo is stored in plaintext: in Postgres, in Supabase's backups, in a dump, and in the photo bucket. Whoever gets the database password, a backup or the bucket's secret key reads the catalogs of every account.
- **The server holds what opens the data only during a request.** A token is `loot_` and 128 random bits ([ADR-0006](0006-token-accounts.md)). It arrives on every request as a Bearer header, and the database stores only its SHA-256. A key derived from the token in another way cannot be recomputed from anything the database holds.
- **The server needs the plaintext anyway.** The three agents' tools read and write the catalog in the middle of a run, on the server. Recognition, the privacy check, the embeddings, the refresh of the functions and every prompt send the plaintext through the server to OpenRouter.
- **The alternatives weighed:**
  - **Encryption in the browser with WebCrypto, end to end:**
    - **The agents' tools would run in the browser,** each call a round trip over the stream with the run suspended, for three agents. A phone that hides its tab would break the run.
    - **The search would move to the browser,** with every vector downloaded and kept in IndexedDB. Measured on an M3, decluttering's comparison of every pair of functions takes 1.1 s at 500 items and 17.6 s at 2,000 in JavaScript, 5 ms and 86 ms in numpy on the server.
    - **The server would still see the plaintext** of every request that reaches a model.
    - **It protects nothing more against a breach of the database,** and nothing against a compromised server either, because the same host serves the app's JavaScript.
  - **The provider's disk encryption, pgcrypto, or a key in an environment variable:** the key sits beside the app, and a dump through the app's own connection reads the plaintext.
  - **An encryption that keeps distances, to search with pgvector:** it leaks what the vectors are near to, and inversion attacks recover much of a text from its vector.
  - **A slow derivation, such as PBKDF2 or Argon2:** it guards a password of low entropy against guessing. A token has 128 random bits.

## Decision

- **The account key and its wrappings:**
  - **The token key:** HKDF-SHA256 of the token, with the account's ID as the salt and `minifull token key v1` as the info, 256 bits. It is derived for each request and never stored.
  - **The account key:** 256 random bits, made with the account. It is stored only sealed: by the token key, in `accounts.wrapped_key`, and by the key of each passkey and of each sign-in, in their own rows ([ADR-0030](0030-passkey-sign-in.md)). A new token seals the same 32 bytes again, and no data changes.
- **The request unwraps the account key** in `account_key`, from the credential that `current_credential` already looks up: the token, or a sign-in that a passkey opened. The key lives in the request's memory and in the closures of its background tasks. No log line, error, response or stored row holds it.
- **A sealed value** is AES-256-GCM: a version byte, a random 96-bit nonce, the ciphertext and the 128-bit tag. Its associated data name the table, the column and the row, so a value moved to another row or column does not open. An account's values open only with its own key. The format is WebCrypto's, so a browser could open it with the same keys.
- **What is sealed:**
  - **`items`:** one `payload`, which holds the fields of the item, its functions with their sources, and the hash of the text that the refresh of the functions read; the thumbnail; `embedding`, the item's embedding with the hash of the text it was made from; and `function_embeddings`, the embedding of each function, by the function's text.
  - **`notes`:** the text.
  - **`trials`:** the substitutes.
  - **`decluttering_sessions`:** the target and the turns.
  - **`before_you_buy_sessions`:** the thing, the thumbnail and the turns.
  - **`assistant_messages`:** the person's message and the answer.
  - **The photos in the store,** under their file names.
- **What stays open:** the IDs, the numbers and the times; the links between rows, such as the container of an item, the related item of a note, the items near a Before you buy thing and the session of a trial; the statuses and the outcomes; the days of a trial; the photo's file name and type; the model of an item's vectors, so that a stale vector shows; the sources and the positions of the notes; the usage records; the photo deletions; and the knowledge base, a library that all accounts share.
- **The functions and the vectors are part of the item.** `item_functions` and `item_embeddings` go. A function is a text, a source and a time inside the payload, and nothing outside the item names it. The hashes inside the payload and the vectors are SHA-256, which the seal hides. They need no key of their own.
- **The vectors are read only by the searches,** each search the column it compares: the catalog search, the duplicate check and Before you buy the items' embeddings, and decluttering the functions'. The ORM defers both columns, so a read of items does not load them.
- **A vector is kept as 8-bit integers,** scaled so that its largest value is 127, a quarter of the provider's 32-bit floats. The cosine ignores the scale, so nothing keeps it, and a query is compared at full precision. On the seed, the [vectors eval](../testing.md#vectors-eval) found that this changed no search's items, while fewer dimensions changed some.
- **A vector never belongs to a text the item no longer has.** The save drops the stale vectors in its own transaction. The background task embeds what is missing, then writes under the database's write lock, after checking the text again.
- **The searches run in numpy:**
  - **Every search reads its account's vectors at once,** opens them and compares them as one matrix: the catalog search, the duplicate check, the items near a Before you buy thing and the replacements of decluttering.
  - **The measures and the thresholds do not change:** the cosine similarity, with the ties broken by the name.
  - **The knowledge base keeps its own search,** over vectors and a full-text index that nothing seals, because they hold no account's content ([ADR-0033](0033-one-image-with-sqlite.md)).
- **The queries over the content move to Python:** the filters and the order of `list_items`, the groups and sums of `summarize_items`, and every other reader that filtered or sorted by a field that is now sealed. A catalog has hundreds of rows, and reading it whole is cheap.
- **No data is migrated.** The server has no tokens, so it cannot seal the rows that exist. One migration replaces the old ones and creates the sealed schema, and a database that exists is recreated, with its photos ([backend/README.md](../../backend/README.md#database)). The seed makes the demo account again, sealed.

## Consequences

- **A breach of the database, its backups or the bucket, without a token, reads no item, note, function, vector, session, trial's substitutes, conversation, thumbnail or photo.** It still reads how many items each account has and when they changed, which have photos, the tree of the containers, the days and outcomes of the trials, the statuses of the sessions, and what the models cost.
- **What it does not protect against:**
  - **A leaked token** opens its account, as before, until it is replaced ([ADR-0030](0030-passkey-sign-in.md)).
  - **A compromised server or deploy** sees the plaintext of the requests it serves.
  - **The providers** get the plaintext they got before: OpenRouter, and LangSmith when its key is set.
- **Nothing reads an account's data without its credentials,** its token or a passkey, the operator included:
  - **`app.search.backfill`** embeds one account, whose token it reads from stdin. A scheduled backfill over every account is no longer possible.
  - **A change of the embedding model** reaches an account through the backfill with its token, or through the account's next saves.
  - **The periodic deletion of photos** needs no content and keeps running.
  - **The `sqlite3` shell** shows ciphertext. Looking into an account's data needs its token.
- **A lost token loses the data for good,** unless the account has a passkey ([ADR-0030](0030-passkey-sign-in.md)). No one can recover a token, and no one else can read the data.
- **The backups taken before the database was recreated** keep the old plaintext until they expire.
- **Each search reads the account's vectors from the database,** 1 KB per item, or for decluttering 1 KB per function: at 1,000 items with three functions each, 1 MB for a search by the item and 3 MB for decluttering. That traffic counts against the database plan's egress. A larger catalog may want the sealed vectors cached in the process.
- **The schema is smaller:** two tables fewer, and the item's fields in one column, which a new field joins without a migration.
- **The API, `openapi.json` and the frontend do not change.**
- **`cryptography` and `numpy`, already in the lock through other packages, become direct dependencies.** No new external service.
