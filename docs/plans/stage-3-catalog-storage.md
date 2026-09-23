# Stage 3 — Accounts and catalog storage on the server

**Status:** Proposal · **Depends on:** Stage 1; D1, D2 (3a); D3 (3b) in the [roadmap](../roadmap.md) · **Decisions:** [ADR-0006](../adr/0006-token-accounts.md)

## Goal

Make confirmed inventory items available to server-side search (Stage 4) and to the assistant (Stage 5), without losing existing local catalogs. Each catalog belongs to an anonymous token account.

The stage has two parts. 3a builds accounts, the storage and the API against seed data. 3b brings in real local catalogs and adds the protections a non-local deployment needs.

## 3a — Accounts, item model, CRUD API, seed data

- **Accounts** ([ADR-0006](../adr/0006-token-accounts.md)):
  - `POST /api/accounts` creates an account and returns its token (`saccus_` plus 32 hex characters). The server stores only the token's SHA-256 hash. The account has a separate internal ID.
  - `GET /api/accounts/me` checks a token. It returns the account's creation date and item count.
  - Every other endpoint requires `Authorization: Bearer <token>` and scopes every query to the account. This includes `POST /api/recognize`, but not the health check.
  - The token never appears in a URL. A logging filter redacts anything that matches the token pattern, as a second line of defense.
  - Add the token pattern to the pre-commit scan in `AGENTS.md`.
- **Storage proposal:**
  - SQLite through SQLAlchemy 2.x with Alembic migrations, plus image files on disk (`backend/data/`, gitignored).
  - It fits single-user scale, needs no operations work, is backed up by copying one directory, and works in a copied `backend/`.
  - If Stage 4 needs Postgres and pgvector, revisit this in that stage's ADR.
- **Item model:**
  - It mirrors `Item` in `frontend/src/db.ts`, with the same field names and stable UUIDs, and `detected` as a JSON column.
  - Every item has an `account_id` from the first migration.
  - A JSON `extra` column keeps imported fields the server does not model yet.
- **Normalization:**
  - The backend validates and normalizes on write, as `normalizeItem()` does in the frontend.
  - Port the domain normalizers with golden fixtures, the same way Stage 1 ported recognition validation.
- **API:**
  - `GET` and `POST /api/items`. The list returns thumbnails inline, as `item.thumbnail` does today, because an `<img>` element cannot send the token.
  - `GET`, `PATCH` and `DELETE /api/items/{id}`
  - `PUT` and `GET /api/items/{id}/photo`. The frontend fetches the photo with the token and shows it through a blob URL.
  - The contract is published through OpenAPI and generated types, as in Stage 1.
- **Photos:**
  - Stored photos are the confirmed crops, with thumbnails generated server-side. Original capture photos are not kept (D2).
  - Deleting an item deletes its files.
- **Seed data:**
  - A synthetic catalog of about 50 items, a few with photos, lives in `backend/seed/`.
  - A CLI command loads it into a new account and prints that account's token.
  - Stage 4 evaluates search against it.
- **Frontend** (assuming D1 = the server is the source of truth):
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
- **Tests:**
  - Account A cannot read or change account B's items, or fetch its photos.
  - Unknown and malformed tokens get 401.
  - No token appears in the captured logs.

## 3b — Local catalog migration, account management, limits

- **Migration:** reuse the existing gzip JSON export (`schemaVersion: 2`) as the import format.
  - `POST /api/import` imports into the current account. It is idempotent by item ID and reports how many items were created, updated and skipped.
  - Settings → Storage gets an "Upload local catalog to server" action.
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
- **Privacy (D3):** write the ADR before any non-local deployment. The data is pseudonymous rather than anonymous ([ADR-0006](../adr/0006-token-accounts.md)).

## Acceptance criteria

- Entering the token on another device, or after clearing browser storage, brings back all confirmed items and their photos.
- A local catalog migrates into an account with all records and photos, and repeating the import changes nothing.
- Editing or deleting an item updates its record, files and, from Stage 4 on, its search index consistently.
- One account's token cannot reach another account's records or images.
- No token appears in any URL or log line.
- A rotated token stops working immediately. A deleted account leaves no records or files behind.
- The retention, backup and lost-token behavior is documented, and tested where it can be.
