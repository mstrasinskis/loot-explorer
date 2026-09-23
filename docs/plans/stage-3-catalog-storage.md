# Stage 3 — Catalog storage on the server

**Status:** Proposal · **Depends on:** Stage 1; D1, D2 (3a); D3 (3b) in the [roadmap](../roadmap.md)

## Goal

Make confirmed inventory items available to server-side search (Stage 4) and to the assistant (Stage 5), without losing existing local catalogs.

The stage has two parts. 3a builds the storage and the API against seed data. 3b brings in real local catalogs and adds the protections a non-local deployment needs.

## 3a — Item model, CRUD API, seed data

- **Storage proposal:**
  - SQLite through SQLAlchemy 2.x with Alembic migrations, plus image files on disk (`backend/data/`, gitignored).
  - It fits single-user scale, needs no operations work, is backed up by copying one directory, and works in a copied `backend/`.
  - If Stage 4 needs Postgres and pgvector, revisit this in that stage's ADR.
- **Item model:**
  - It mirrors `Item` in `frontend/src/db.ts`, with the same field names and stable UUIDs, and `detected` as a JSON column.
  - A JSON `extra` column keeps imported fields the server does not model yet.
- **Normalization:**
  - The backend validates and normalizes on write, as `normalizeItem()` does in the frontend.
  - Port the domain normalizers with golden fixtures, the same way Stage 1 ported recognition validation.
- **API:**
  - `GET` and `POST /api/items`
  - `GET`, `PATCH` and `DELETE /api/items/{id}`
  - `PUT` and `GET /api/items/{id}/photo`
  - `GET /api/items/{id}/thumbnail`
  - The contract is published through OpenAPI and generated types, as in Stage 1.
- **Photos:**
  - Stored photos are the confirmed crops, with thumbnails generated server-side. Original capture photos are not kept (D2).
  - Deleting an item deletes its files.
- **Seed data:** a synthetic catalog of about 50 items, a few with photos, in `backend/seed/`, loaded by a CLI command. Stage 4 evaluates search against it.
- **Frontend** (assuming D1 = the server is the source of truth):
  - `itemStore.ts` keeps its function signatures and calls the API instead of Dexie.
  - Reads move from `useLiveQuery` to TanStack Query.
  - Do this in steps: the read path, then writes, then photos.

## 3b — Local catalog migration, access tokens, limits

- **Migration:** reuse the existing gzip JSON export (`schemaVersion: 2`) as the import format.
  - `POST /api/import` is idempotent by item ID and reports how many items were created, updated and skipped.
  - Settings → Storage gets an "Upload local catalog to server" action.
  - Items and photos must survive a round trip byte for byte.
- **Access tokens:**
  - One random 256-bit token per catalog, stored only as a hash and sent as `Authorization: Bearer`.
  - Every query is scoped to the token's catalog.
  - Tokens can be rotated (issue a new one, revoke the old one).
  - Tests prove that token A cannot read, change or fetch photos from catalog B.
- **Lost tokens:** there are no accounts, so there is no self-service recovery. This must be stated in the UI and the docs.
  - A lost token means lost access.
  - The token is shown once, with a prompt to save it.
  - The operator can issue a new token with an admin CLI that needs server access.
  - Users keep local exports as backups.
- **Limits:**
  - upload size, and items per catalog
  - recognition requests per token per day
  - a daily spending budget for the server-owned OpenRouter key
  - exceeded limits return 429
- **Privacy (D3):** write the ADR before any non-local deployment.

## Acceptance criteria

- Confirmed items and their photos survive clearing browser storage and can be retrieved through the API.
- A local catalog migrates with all records and photos, and repeating the import changes nothing.
- Editing or deleting an item updates its record, files and, from Stage 4 on, its search index consistently.
- One catalog's token cannot reach another catalog's records or images.
- The retention, backup and lost-token behavior is documented, and tested where it can be.
