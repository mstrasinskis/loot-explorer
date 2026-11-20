# Changelog

What each release changes for the people who run the app and use it. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html) as [ADR-0035](docs/adr/0035-releases-and-versions.md) reads it.

## [Unreleased]

### Upgrading

- **No data of 0.1.0 is carried over.** Its catalogs stay in its Postgres, which nothing reads any more, and its photos in `backend/data/photos/`, sealed by keys that the new database lacks. With the server stopped, set `ENCRYPTION_KEY` in `backend/.env` to what `openssl rand -hex 32` prints, delete `backend/data/`, then, in `backend/`, run `uv run alembic upgrade head`, the knowledge base's ingestion `uv run python -m app.knowledge.ingest`, and, for the demo catalog, the seed, which asks for the catalog's name and password ([backend/README.md](backend/README.md#database)). A data directory made before the accounts with a name and a password is deleted the same way. The Postgres container of 0.1.0 and its volume serve nothing now, and whoever runs them may remove them.

- **Keep the instance key.** `ENCRYPTION_KEY` opens every catalog of the instance, and a copy of the data directory opens nothing without it. Keep it in a password manager, apart from the data and its copies: a lost key loses every catalog, and whoever holds both can read them all.

### Added

- Accounts with a name and a password. A catalog opens on any device with its name and password, or with a passkey added in Settings. Settings shows the name, changes the password, signs this device or every device out, and deletes the catalog with the password.
- After five wrong passwords in a row for a name, the next try waits a minute, then twice as long after each further wrong one, up to fifteen minutes.
- The server checks at most four sign-ins with a password at once and on two cores at most. Under a flood of sign-ins, the next one is turned away at once, to try again a second later, and counts as no wrong password, while the rest of the app keeps answering.
- Two commands for whoever runs the instance: `python -m app.auth.reset_password NAME` sets a new password for a person who forgot theirs and signs their devices out, and `python -m app.auth.accounts` lists the accounts.
- The settings `ENCRYPTION_KEY`, which the server requires, the instance key that wraps every account's key, and `ENCRYPTION_KEY_PREVIOUS`, with which the next start wraps every account key again under a new `ENCRYPTION_KEY`.

### Changed

- Sign-up closes once the instance has a catalog. With `SIGNUP_PASSWORD` set, it stays open to whoever has that password, the first catalog included.
- Passkeys are a quicker way in beside the password, added and removed in Settings with the password, and seal nothing.
- The current password confirms a new password, a passkey's adding and removal and the catalog's deletion, and a new password signs every other device out.
- The seed asks for the new catalog's name and password, and the backfill embeds the items of one account, by its name, or of every account, without an account's credential.
- The database is SQLite: one file, `loot-explorer.db`, beside the photos in one data directory, `backend/data/` unless `DATA_DIR` names another. Neither the app nor its tests need Docker or a database server any more.
- The knowledge base ranks its full text with SQLite's FTS5, under Porter stemming, in place of Postgres's, so an answer from it may cite other advice than before.

### Removed

- The cloud deployment on Render and Supabase: `render.yaml`, the backend's Dockerfile, the predeploy script and the runbook of the deployment. One image that a person runs on a host of their own is to take its place.
- The account token, with its backup in Settings, the creation of a catalog with a passkey alone, and the passkeys' PRF, with the routes `/api/accounts/me/token`, `/api/accounts/with-passkey`, `/api/accounts/with-passkey/options` and `/api/passkeys/confirmations/options`.
- The settings `DATABASE_URL`, `POSTGRES_PASSWORD`, `PHOTO_DIR`, `PHOTO_STORE`, `SUPABASE_URL`, `SUPABASE_SECRET_KEY` and `SUPABASE_STORAGE_BUCKET`, with `backend/compose.yaml`.

## [0.1.0] - 2026-11-20

The first version with a tag: the app before the move to self-hosting ([ADR-0033](docs/adr/0033-one-image-with-sqlite.md)), a React app over a FastAPI server with Postgres, deployed to Render and Supabase. The [README](README.md) says what it does.

### Added

- The license: the code is under [AGPL-3.0-only](LICENSE).

### Removed

- The demo credentials of the author's cloud instance, from the README.
