# ADR-0028: The account's data is sealed at rest under a key of its own

**Status:** Superseded by [ADR-0039](0039-no-encryption-at-rest.md) · 2026-12-10

## Context

- **A breach of the database reads everything.** Every item, note, function, embedding, session, trial, conversation, thumbnail and photo is stored in plaintext: in Postgres, in Supabase's backups, in a dump, and in the photo bucket. Whoever gets the database password, a backup or the bucket's secret key reads the catalogs of every account.
- **The server holds what opens the data only during a request.** A token is `loot_` and 128 random bits ([ADR-0006](0006-token-accounts.md)). It arrives on every request as a Bearer header, and the database stores only its SHA-256. A key derived from the token in another way cannot be recomputed from anything the database holds.
- **The server needs the plaintext anyway.** The three agents' tools read and write the catalog in the middle of a run, on the server. Recognition, the embeddings, the refresh of the functions and every prompt send the plaintext through the server to OpenRouter.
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

- **The account key:** 256 random bits, made with the account. It is stored only sealed, once, in `accounts.wrapped_key`, by a key that HKDF-SHA256 derives from the instance key, `ENCRYPTION_KEY`, with the info `loot-explorer account key wrapping v1` ([ADR-0034](0034-password-accounts-and-an-instance-key.md)). A new instance key seals the same 32 bytes again, and no data changes.
- **The request unwraps the account key** in `account_key`, with the instance key, once `current_credential` has found the account by its sign-in. The key lives in the request's memory and in the closures of its background tasks. No log line, error, response or stored row holds it.
- **A sealed value** is AES-256-GCM: a version byte, a random 96-bit nonce, the ciphertext and the 128-bit tag. Its associated data name the table, the column and the row, so a value moved to another row or column does not open. An account's values open only with its own key. The format is WebCrypto's, so a browser could open it with the same keys.
- **What is sealed:**
  - **`items`:** one `payload`, which holds the fields of the item, its functions with their sources, and the hash of the text that the refresh of the functions read; the thumbnail; `embedding`, the item's embedding with the hash of the text it was made from; and `function_embeddings`, the embedding of each function, by the function's text.
  - **`notes`:** the text.
  - **`before_you_buy_sessions`:** the thing, the thumbnail and the turns.
  - **`pair_verdicts`:** the verdict of the search for replaceable things on a pair of items, with the hash of what its judge read ([ADR-0036](0036-decluttering-in-the-chat.md)).
  - **`assistant_messages`:** the person's message and the answer.
  - **`assistant_summaries`:** the summary of the older exchanges.
  - **The photos in the store,** under their file names.
- **What stays open:** the IDs, the numbers and the times; the links between rows, such as the container of an item, the related item of a note, the items near a Before you buy thing and the two items of a verdict; the statuses and the outcomes of the Before you buy sessions; the photo's file name and type; the model of an item's vectors, so that a stale vector shows; the sources and the positions of the notes; the usage records; the photo deletions; and the knowledge base, a library that all accounts share.
- **The functions and the vectors are part of the item.** `item_functions` and `item_embeddings` go. A function is a text, a source and a time inside the payload, and nothing outside the item names it. The hashes inside the payload and the vectors are SHA-256, which the seal hides. They need no key of their own.
- **The vectors are read only by the searches,** each search the column it compares: the catalog search, the duplicate check and Before you buy the items' embeddings, and the search for replaceable things the functions'. The ORM defers both columns, so a read of items does not load them.
- **A vector is kept as 8-bit integers,** scaled so that its largest value is 127, a quarter of the provider's 32-bit floats. The cosine ignores the scale, so nothing keeps it, and a query is compared at full precision. On the seed, the [vectors eval](../testing.md#vectors-eval) found that this changed no search's items, while fewer dimensions changed some.
- **A vector never belongs to a text the item no longer has.** The save drops the stale vectors in its own transaction. The background task embeds what is missing, then writes under the database's write lock, after checking the text again.
- **The searches run in numpy:**
  - **Every search reads its account's vectors at once,** opens them and compares them as one matrix: the catalog search, the duplicate check, the items near a Before you buy thing and the candidate pairs of the search for replaceable things.
  - **The measures and the thresholds do not change:** the cosine similarity, with the ties broken by the name.
  - **The knowledge base keeps its own search,** over vectors and a full-text index that nothing seals, because they hold no account's content ([ADR-0033](0033-one-image-with-sqlite.md)).
- **The queries over the content move to Python:** the filters and the order of `list_items`, the groups and sums of `summarize_items`, and every other reader that filtered or sorted by a field that is now sealed. A catalog has hundreds of rows, and reading it whole is cheap.
- **No data is migrated.** One migration creates the sealed schema, and a database from before the seal is recreated, with its photos ([backend/README.md](../../backend/README.md#database)). The seed makes the demo account again, sealed.

## Consequences

- **A copy of the database or the photos, without the instance key, reads no item, note, function, vector, mark, session, verdict, conversation, thumbnail or photo.** It still reads how many items each account has and when they changed, which have photos, the tree of the containers, which pairs of items have a verdict and when it was made, the statuses and outcomes of the Before you buy sessions, what the models cost, and the accounts' names, password hashes and passkeys ([ADR-0034](0034-password-accounts-and-an-instance-key.md)).
- **What it does not protect against:**
  - **Whoever holds the instance key and the data,** the person who runs the instance included, reads every catalog on it.
  - **A leaked sign-in or password** opens its account, until the sign-in ends or the password changes.
  - **A compromised server** sees the plaintext of the requests it serves.
  - **The providers** get the plaintext they got before: OpenRouter, and LangSmith when its key is set.
- **The instance key opens every account's data, outside a request too,** with no credential of an account:
  - **`app.search.backfill`** embeds the items of one account, by its name, or of every account.
  - **A change of the embedding model** reaches every account through the backfill, or an account through its next saves.
  - **The periodic deletion of photos** needs no content and keeps running.
  - **The `sqlite3` shell** shows ciphertext.
- **A lost instance key loses every catalog on the instance,** and nobody recovers it. A forgotten password loses nothing: whoever runs the instance sets a new one.
- **The backups taken before the database was recreated** keep the old plaintext until they expire.
- **Each search reads the account's vectors from the database,** 1 KB per item, or for the search for replaceable things 1 KB per function: at 1,000 items with three functions each, 1 MB for a search by the item and 3 MB for the search for replaceable things. That traffic counts against the database plan's egress. A larger catalog may want the sealed vectors cached in the process.
- **The schema is smaller:** two tables fewer, and the item's fields in one column, which a new field joins without a migration.
- **The API, `openapi.json` and the frontend do not change.**
- **`cryptography` and `numpy`, already in the lock through other packages, become direct dependencies.** No new external service.
