# ADR-0007: Postgres with pgvector for the catalog and search

**Status:** Accepted · 2026-09-23 · One point superseded by [ADR-0012](0012-own-catalog-search-and-embeddings.md) on 2026-09-25

## Context

From Stage 3a the catalog lives on the server ([ADR-0006](0006-token-accounts.md)), and Stage 4 needs a vector store for semantic search. The draft Stage 3a plan proposed SQLite and left the vector store open. The candidates were:

- **sqlite-vec** next to a SQLite catalog. A spike showed that it works, including per-account partitioning. LangChain's community `SQLiteVec` store has no filters and no deletion, so it would need a custom `VectorStore`.
- **Chroma:** a second storage system next to the catalog. `chromadb` 1.5.9 has 28 core dependencies.
- **pgvector** in Postgres.

The author prefers pgvector, for two reasons:

- A later move to managed Postgres, such as Supabase, stays open. *(It stayed open until 2026-09-27, when the move left the backlog: none is planned.)* *(On 2026-09-28, [ADR-0013](0013-render-and-supabase.md) made the move for the cloud: Supabase's Postgres, reached through its session pooler as plain Postgres. The author's machine keeps the container.)*
- Postgres with pgvector is a widely used stack, worth practising.

pgvector only makes sense if the whole catalog lives in Postgres. A SQLite catalog with a separate Postgres for vectors would mean two databases to keep in sync.

## Decision

- **One database:** from Stage 3a, Postgres is the backend's only database. It holds accounts, items and, from Stage 4, embeddings. SQLite is not used, not even in tests.
- **Only the backend reaches the database:**
  - The browser talks only to our API. It never connects to the database. It never uses a database provider's SDK or APIs either, such as Supabase's `supabase-js`, REST, Realtime, Auth or Storage.
  - A managed provider is used as plain Postgres through `DATABASE_URL`.
  - Authorization stays in the backend ([ADR-0006](0006-token-accounts.md)), so the design needs no row-level security. *(From 2026-09-30, every table has row-level security enabled with no policy, as a second lock against Supabase's Data API in the cloud ([ADR-0013](0013-render-and-supabase.md)). It authorizes nothing: the backend owns the tables and bypasses it.)*
- **Data access:**
  - The backend uses async SQLAlchemy 2.x with the asyncpg driver, and Alembic migrations.
  - `langchain-postgres` builds on the same `AsyncEngine`, so the catalog and search share one connection pool.
- **Embeddings (Stage 4):**
  - They live in their own table next to `items`, with one row per item. Each row stores the account ID and references its item with `ON DELETE CASCADE`.
  - The column is `vector(n)`, where n is the dimension of the model chosen in D4.
  - Search is exact at first, with no approximate index. At personal-catalog scale, a scan filtered by account is fast, and it misses nothing.
  - The LangChain vector store is `PGVectorStore` from `langchain-postgres`, over our own Alembic-managed table. If the package gets in the way, a small `VectorStore` over the same table replaces it.
- **Photos:**
  - Full-size photos stay files outside the database, behind one storage module.
  - Thumbnails may be stored with the item, because the item list returns them inline.
- **Local development:** `backend/compose.yaml` runs a pinned `pgvector/pgvector` image, with pgvector 0.8 or later. It listens on `127.0.0.1` only.
- **Tests:** testcontainers starts the same image for the test session.
- **Enforcement of the browser rule:**
  - From Stage 3a, a Biome `noRestrictedImports` rule in `frontend/` forbids `@supabase/*` packages.
  - The Stage 6 Content Security Policy limits `connect-src` to the app's own origin. At run time the browser then cannot call any other service, Supabase included. *(The deployment left Stage 6 on 2026-09-27, and the policy with it. A deployment would still need it.)* *(Stage 7 prepared a deployment on 2026-09-28 without the policy, and the policy blocked going live in the [backlog](../backlog.md). On Render the site and the backend are two origins, so `connect-src` names the backend's.)* *(On 2026-09-29 the Render site got the policy, with `connect-src` limited to its own origin and the backend's.)*

## Consequences

- **Docker is required** to run and test the backend.
  - A copy of `backend/` still runs on its own ([ADR-0001](0001-monorepo-layout.md)), on a machine with Docker.
  - Tests need no `.env`, because testcontainers creates its own credentials.
- **Filters and ranking share one query:**
  - Account, category and other filters combine with vector ranking in SQL.
  - Deleting an item deletes its embedding.
- **Items and their embeddings are written in separate transactions:**
  - `PGVectorStore` writes through its own connection and commits by itself, so an embedding is written after its item commits.
  - That is acceptable, because the embedding call goes to an external API and must not run inside a database transaction.
  - Stage 4's template version and text hash find missing and stale embeddings.
- **`langchain-postgres` is young:**
  - Version 0.0.18 pins the Python `pgvector` package below 0.4, while 0.5.0 is current.
  - It pulls in psycopg 3 next to asyncpg.
  - Its legacy `PGVector` class is deprecated, and many tutorials still show it.
- **The dimension is fixed.** Changing the embedding model means a migration and re-embedding every item.
- **Approximate indexes need care.** If one is added later:
  - HNSW indexes at most 2,000 dimensions for `vector` and 4,000 for `halfvec`. D4 should take this into account.
  - pgvector applies filters after the index scan, so a per-account filter can return fewer results than requested. Iterative scans (`hnsw.iterative_scan`, pgvector 0.8 or later) are then needed.
- **Backups** use `pg_dump`, plus a copy of the photo directory.
- **Async SQLAlchemy** does not lazy-load relationships, so queries must load what they need explicitly.
- **A managed Postgres,** such as Supabase, Neon or RDS, is a new external service and needs its own ADR. The [backlog](../backlog.md) lists what to check. *(The backlog entry was deleted on 2026-09-27: no move is planned, and the database stays a container on the author's machine. The rule stands.)* *(ADR-0013 is that ADR, for Supabase, from 2026-09-28.)*
