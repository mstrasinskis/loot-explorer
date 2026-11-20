# ADR-0007: Postgres with pgvector for the catalog and search

**Status:** Superseded by [ADR-0033](0033-one-image-with-sqlite.md) · 2026-11-20

## Context

The catalog lives on the server ([ADR-0006](0006-token-accounts.md)), and search needs a vector store for the embeddings. The draft plan proposed SQLite and left the vector store open. The candidates were:

- **sqlite-vec** next to a SQLite catalog. A spike showed that it works, including per-account partitioning. LangChain's community `SQLiteVec` store has no filters and no deletion, so it would need a custom `VectorStore`.
- **Chroma:** a second storage system next to the catalog. `chromadb` 1.5.9 has 28 core dependencies.
- **pgvector** in Postgres.

The author prefers pgvector, for two reasons:

- A move to a managed Postgres stays open, and [ADR-0013](0013-render-and-supabase.md) made it for the cloud: Supabase's Postgres, reached through its session pooler as plain Postgres. The author's machine keeps the container.
- Postgres with pgvector is a widely used stack, worth practising.

pgvector only makes sense if the whole catalog lives in Postgres. A SQLite catalog with a separate Postgres for vectors would mean two databases to keep in sync.

## Decision

- **One database:** Postgres is the backend's only database. It holds the accounts, the items, their embeddings, the usage records and the knowledge-base chunks. SQLite is not used, not even in tests.
- **Only the backend reaches the database:**
  - The browser talks only to our API. It never connects to the database. It never uses a database provider's SDK or APIs either, such as Supabase's `supabase-js`, REST, Realtime, Auth or Storage.
  - A managed provider is used as plain Postgres through `DATABASE_URL`.
  - Authorization stays in the backend ([ADR-0006](0006-token-accounts.md)). Every table still has row-level security enabled, with no policy, as a second lock against Supabase's Data API in the cloud ([ADR-0013](0013-render-and-supabase.md)). It authorizes nothing: the backend owns the tables and bypasses it.
- **Data access:**
  - The backend uses async SQLAlchemy 2.x with the asyncpg driver, and Alembic migrations.
  - The knowledge base's `PGVectorStore` from `langchain-postgres` builds on the same `AsyncEngine`, so the catalog and the knowledge base share one connection pool.
- **Embeddings:**
  - The item embeddings and the vectors of the functions are sealed in the item's row by the account's key, so pgvector cannot read them: our own code writes them, and opens and compares them in numpy ([ADR-0012](0012-own-catalog-search-and-embeddings.md), [ADR-0028](0028-encryption-at-rest.md)).
  - pgvector serves the knowledge base, whose column is `vector(n)`, where n is the dimension of the embedding model ([D4](../backlog.md#provisional-embedding-model-d4)). It uses `PGVectorStore` over our own Alembic-managed table.
  - Search is exact, with no approximate index. At personal-catalog scale, comparing every vector of an account is fast, and it misses nothing.
- **Photos:**
  - Photos stay outside the database, behind the `PhotoStore` interface: files on the author's machine, objects in a private Supabase Storage bucket in the cloud ([ADR-0013](0013-render-and-supabase.md)).
  - Thumbnails live in the item row, sealed, and only their own route reads them ([ADR-0029](0029-pictures-on-the-device.md)).
- **Local development:** `backend/compose.yaml` runs a pinned `pgvector/pgvector` image, with pgvector 0.8 or later. It listens on `127.0.0.1` only.
- **Tests:** testcontainers starts the same image for the test session.
- **Enforcement of the browser rule:**
  - A Biome `noRestrictedImports` rule in `frontend/` forbids `@supabase/*` packages.
  - The Render site's Content Security Policy limits `connect-src` to the site's own origin and the backend's. At run time the browser then cannot call any other service, Supabase included ([ADR-0013](0013-render-and-supabase.md)).

## Consequences

- **Docker is required** to run and test the backend.
  - A copy of `backend/` still runs on its own ([ADR-0001](0001-monorepo-layout.md)), on a machine with Docker.
  - Tests need no `.env`, because testcontainers creates its own credentials.
- **Deleting an item deletes its vectors,** which its row holds.
- **Items and their embeddings are written in separate transactions:** a background task embeds an item after it commits, because the embedding call goes to an external API and must not run inside a database transaction. The template version and the text hash find missing and stale embeddings.
- **`langchain-postgres` is young:**
  - Version 0.0.18 pins the Python `pgvector` package below 0.4.
  - It pulls in psycopg 3 next to asyncpg.
  - Its legacy `PGVector` class is deprecated, and many tutorials still show it.
- **The knowledge base's dimension is fixed.** Changing the embedding model means a migration of its column and a new ingestion, and every account's items embedded again, through their saves or the backfill with each account's token.
- **An approximate index could serve only the knowledge base,** whose vectors are open. If one is added later:
  - HNSW indexes at most 2,000 dimensions for `vector` and 4,000 for `halfvec`.
  - pgvector applies filters after the index scan, so the filter by the kind of a document can return fewer results than requested. Iterative scans (`hnsw.iterative_scan`, pgvector 0.8 or later) are then needed.
- **Backups** use `pg_dump`, plus a copy of the photos: the directory on the author's machine, a download of the bucket in the cloud ([backlog](../backlog.md#backups-of-the-clouds-photos)).
- **Async SQLAlchemy** does not lazy-load relationships, so queries must load what they need explicitly.
- **A managed Postgres** is a new external service and needs its own ADR. ADR-0013 is the one for Supabase.
