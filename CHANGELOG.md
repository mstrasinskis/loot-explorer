# Changelog

What each release changes for the people who run the app and use it. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html) as [ADR-0035](docs/adr/0035-releases-and-versions.md) reads it.

## [Unreleased]

### Upgrading

- **No data of 0.1.0 is carried over.** Its catalogs stay in its Postgres, which nothing reads any more, and its photos in `backend/data/photos/`, sealed by keys that the new database lacks. With the server stopped, delete `backend/data/`, then, in `backend/`, run `uv run alembic upgrade head`, the knowledge base's ingestion `uv run python -m app.knowledge.ingest`, and, for the demo catalog, the seed ([backend/README.md](backend/README.md#database)). The Postgres container of 0.1.0 and its volume serve nothing now, and whoever runs them may remove them.

### Changed

- The database is SQLite: one file, `loot-explorer.db`, beside the photos in one data directory, `backend/data/` unless `DATA_DIR` names another. Neither the app nor its tests need Docker or a database server any more.
- The knowledge base ranks its full text with SQLite's FTS5, under Porter stemming, in place of Postgres's, so an answer from it may cite other advice than before.

### Removed

- The cloud deployment on Render and Supabase: `render.yaml`, the backend's Dockerfile, the predeploy script and the runbook of the deployment. One image that a person runs on a host of their own is to take its place.
- The settings `DATABASE_URL`, `POSTGRES_PASSWORD`, `PHOTO_DIR`, `PHOTO_STORE`, `SUPABASE_URL`, `SUPABASE_SECRET_KEY` and `SUPABASE_STORAGE_BUCKET`, with `backend/compose.yaml`.

## [0.1.0] - 2026-11-20

The first version with a tag: the app before the move to self-hosting ([ADR-0033](docs/adr/0033-one-image-with-sqlite.md)), a React app over a FastAPI server with Postgres, deployed to Render and Supabase. The [README](README.md) says what it does.

### Added

- The license: the code is under [AGPL-3.0-only](LICENSE).

### Removed

- The demo credentials of the author's cloud instance, from the README.
