# Stage 3 — Accounts and catalog storage on the server

**Status:** Proposal · **Depends on:** Stage 1; D3 (3b) in the [roadmap](../roadmap.md) · **Decisions:** [ADR-0006](../adr/0006-token-accounts.md), [ADR-0007](../adr/0007-postgres-pgvector.md), [ADR-0008](../adr/0008-server-catalog.md)

## Goal

Move the catalog to the server, so that search (Stage 4) and the assistant (Stage 5) can use it. Each catalog belongs to an anonymous token account.

There are no users or stored catalogs yet, so nothing is migrated from browsers. The stage has two parts. 3a builds accounts, the storage and the API against seed data. 3b adds backups, account management and the protections a non-local deployment needs.

## 3a — Accounts, item model, CRUD API, seed data

- **Accounts** ([ADR-0006](../adr/0006-token-accounts.md)):
  - `POST /api/accounts` creates an account and returns its token (`saccus_` plus 32 hex characters). The server stores only the token's SHA-256 hash. The account has a separate internal ID.
  - `GET /api/accounts/me` checks a token. It returns the account's creation date and item count.
  - Every other endpoint requires `Authorization: Bearer <token>` and scopes every query to the account. This includes `POST /api/recognize`, but not the health check.
  - The token never appears in a URL. A logging filter redacts anything that matches the token pattern, as a second line of defense.
  - Add the token pattern, and a pattern for database URLs that carry a password, to the pre-commit scan in `AGENTS.md`.
- **Database** ([ADR-0007](../adr/0007-postgres-pgvector.md)):
  - Postgres through async SQLAlchemy 2.x (asyncpg), with Alembic migrations. SQLite is not used anywhere, including tests.
  - `backend/compose.yaml` runs a pinned `pgvector/pgvector` image (pgvector 0.8 or later) with a named volume. It listens on `127.0.0.1` only.
  - The Stage 3a migrations create only relational tables. Stage 4 adds the `vector` extension and the embeddings table.
  - A new `DATABASE_URL` setting holds the connection URL as a `SecretStr`. The local database password lives only in `backend/.env`, and `.env.example` leaves it empty.
  - Tests start the same image with testcontainers, which creates its own credentials. `uv run pytest` therefore needs Docker, but no `.env`. Tests are isolated from each other, for example by rolling back a transaction per test.
  - Backups use `pg_dump`, plus a copy of the photo directory.
- **Item model:**
  - It mirrors `Item` in `frontend/src/db.ts`, with the same field names and stable UUIDs, and `detected` as a JSON column.
  - Every item has an `account_id` from the first migration.
  - Item IDs are unique within an account, not globally. A backup can then be restored into a new account while the old account still exists.
- **Normalization:**
  - The backend validates and normalizes on write, as `normalizeItem()` does in the frontend.
  - Port the domain normalizers with golden fixtures, the same way Stage 1 ported recognition validation.
- **API:**
  - `GET` and `POST /api/items`. The list returns thumbnails inline, as `item.thumbnail` does today, because an `<img>` element cannot send the token.
  - `GET`, `PATCH` and `DELETE /api/items/{id}`
  - `PUT` and `GET /api/items/{id}/photo`. The frontend fetches the photo with the token and shows it through a blob URL.
  - The contract is published through OpenAPI and generated types, as in Stage 1.
- **Photos:**
  - Stored photos are the confirmed crops, with thumbnails generated server-side. Original capture photos are not kept ([ADR-0008](../adr/0008-server-catalog.md)).
  - Full photos are files under `backend/data/` (gitignored), never database columns. One module handles all photo file access, so a later move to object storage stays local.
  - Thumbnails may live in the item row, because the list returns them inline.
  - Deleting an item deletes its files.
- **Seed data:**
  - A synthetic catalog of about 50 items, a few with photos, lives in `backend/seed/`.
  - A CLI command loads it into a new account and prints that account's token.
  - Stage 4 evaluates search against it.
- **Frontend** (the server is the source of truth, [ADR-0008](../adr/0008-server-catalog.md)):
  - **First launch:** a start screen offers "Create a new catalog" and "I have a token".
  - **After creation:** the app shows the token, explains that it cannot be recovered, and offers to copy it. The token field is a password field, so browsers and password managers can save it.
  - **Token storage:** the token lives in `useUserStore`, which needs a settings version bump with a migration.
    - Settings shows the token with a copy button.
    - Signing out removes the token from the browser, after a warning.
  - **API calls:** one API client adds the header to every request.
  - **Catalog code:**
    - `itemStore.ts` keeps its function signatures and calls the API instead of Dexie.
    - Reads move from `useLiveQuery` to TanStack Query.
    - Switch in steps: the read path, then writes, then photos.
    - No stored catalogs exist yet, so nothing is migrated from IndexedDB. After the switch, delete the Dexie catalog code and its dependencies, including the IndexedDB export and import in Settings → Storage.
    - Until 3b brings export and import back through the API, the operator's `pg_dump` is the only backup.
  - **Guardrail:** the frontend talks only to our API. A Biome `noRestrictedImports` rule forbids `@supabase/*` imports ([ADR-0007](../adr/0007-postgres-pgvector.md)).
- **Tests:**
  - Account A cannot read or change account B's items, or fetch its photos.
  - Unknown and malformed tokens get 401.
  - No token appears in the captured logs.

## 3b — Backup, account management, limits

- **Backup (export and import):** with no local catalogs to migrate, import exists only to restore backups. It stays for two reasons:
  - The export is the only recovery for a lost token ([ADR-0006](../adr/0006-token-accounts.md)).
  - It gives users a copy of their data (D3).

  The endpoints:
  - `GET /api/export` returns the account's catalog, photos included, in the existing gzip JSON format (`schemaVersion: 2`). It never includes the token.
  - `POST /api/import` restores a file into the current account. It is idempotent by item ID and reports how many items were created, updated and skipped.
  - Settings → Storage offers export and import again, now through the API.
  - Items and photos must survive a round trip byte for byte.
- **Account management:**
  - **Token rotation:** `POST /api/accounts/me/token` issues a new token, and the old one stops working at once. Rotation is the answer to a leaked token.
  - **Account deletion:** `DELETE /api/accounts/me` deletes the account, its items and photos. From Stage 4 on, it also deletes the account's search index entries.
- **Lost tokens:** there is no recovery for now, and the UI and the docs must say so.
  - A lost token means lost access.
  - The backup is the JSON export: create a new account and import the file.
  - The operator can reissue a token with an admin CLI. This works only for an account the operator can identify, because nobody can prove that they own an anonymous account.
- **Limits:**
  - account creation per IP address per hour
  - outside local development, an invite code, set by the operator, to sign up
  - upload size, and items and photo storage per account
  - recognition requests per account per day
  - a daily spending budget for the server-owned OpenRouter key
  - exceeded limits return 429
- **Privacy (D3):** write the ADR before any non-local deployment. The data is pseudonymous rather than anonymous ([ADR-0006](../adr/0006-token-accounts.md)). D3 is a release blocker in [debt.md](../debt.md).

## Acceptance criteria

- Entering the token on another device, or after clearing browser storage, brings back all confirmed items and their photos.
- An export restores into a new account with all records and photos, while the old account still exists. Repeating the import changes nothing.
- Editing or deleting an item updates its record, files and, from Stage 4 on, its search index consistently.
- One account's token cannot reach another account's records or images.
- No token appears in any URL or log line.
- A copy of `backend/` from a fresh clone passes `uv sync && uv run pytest` on a machine with Docker, without a `.env`.
- A rotated token stops working immediately. A deleted account leaves no records or files behind.
- The retention, backup and lost-token behavior is documented, and tested where it can be.
