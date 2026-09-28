# Stage 7 — Cloud deployment

**Status:** In progress · **Depends on:** Stages 1–6 · **Decision:** [ADR-0013](../adr/0013-render-and-supabase.md)

## Goal

Prepare Saccus to run in the cloud: the frontend and the backend on Render, the database and the photos in Supabase, with local development unchanged. The stage ends with the repository ready and a runbook, [deployment.md](../deployment.md), that takes the author from two empty accounts to a running app. Going live is the author's step, after the gates in [debt.md](../debt.md).

*(Planned on 2026-09-28, when the author decided the shape: a Render Static Site for the frontend; a paid Render Web Service in Frankfurt for the backend, one that never sleeps; Supabase Postgres with pgvector; the photos in Supabase Storage; the knowledge base's Markdown documents in the repository, shipped in the backend's build; a new database and an empty bucket, with no migration of existing data. The author also asked to keep the Docker setup for local development, and how much that complicates the solution. Section 7.1 answers: one interface with two implementations, and nothing else changes locally.)*

## Scope

- **The photo store (7.1):** the photo files behind an interface, with the directory of today for development and the tests, and a Supabase Storage bucket for the cloud.
- **The backend image (7.2):** `backend/Dockerfile`, the image that Render builds and runs, with the knowledge base and the seed inside.
- **The Blueprint (7.3):** `render.yaml`, the two Render services with their settings, and the environment variables that the author enters.
- **The Supabase project (7.4):** what the author creates in Supabase's dashboard, and which values go to Render.
- **Documentation (7.5):** the runbook, the ADR, and the documents that the deployment makes wrong: the `AGENTS.md` files, the READMEs, the architecture overview, the roadmap, the debt register and the course notes.
- **Going live (7.6):** the author's checklist, in the runbook. It is not this stage's work.
- **Out of scope:** migrating the catalogs on the author's machine; the limits of a public service and the privacy terms, which stay in [debt.md](../debt.md); a Content Security Policy; a custom domain; continuous integration; preview environments per pull request.

## 7.1 The photo store

- **Why an interface:** a Render Web Service has an ephemeral disk, so the photos cannot stay files there. Local development keeps its files, so the code needs both.
- **`PhotoStore`,** a protocol in `backend/app/catalog/photos.py`, with `write()`, `read()`, `delete()` and `delete_account()`, each for one account. The layout stays `<account id>/<random name>.<ext>`, and no part of a path comes from the client.
  - `DirectoryPhotoStore(photo_dir)`: the files in `PHOTO_DIR`, as today, with the atomic write and the errors raised again without the path.
  - `SupabasePhotoStore(client, url, secret_key, bucket)`: the objects in a private bucket, through the Storage REST API on the app's `httpx.AsyncClient`. An upload is `POST /storage/v1/object/<bucket>/<path>` with the photo as the body and its MIME type; a download `GET` on the same path; a deletion `DELETE /storage/v1/object/<bucket>` with the paths; an account's deletion lists its prefix and deletes what it finds, page by page. The key goes in the `apikey` header, and as the bearer token, as Supabase's own client sends it. An error status raises `PhotoStoreError`, whose message names the status and the operation, never the path, which holds the account ID, nor the body, which can quote it.
- **Settings:** `PHOTO_STORE`, `directory` by default or `supabase`; `SUPABASE_URL`, the project's URL; `SUPABASE_SECRET_KEY`; `SUPABASE_STORAGE_BUCKET`, `photos` by default. `build_photo_store()` builds the store that `PHOTO_STORE` names, and refuses `supabase` without the URL and the key, as the engine refuses to start without the password. The lifespan in `app/main.py` builds it on `app.state.photos`.
- **Callers:** the service functions of the catalog and the accounts, the routers, the seed, its tests and the evals take a store and never a path.
- **Tests:** the existing photo and account tests keep running on the directory store. `tests/test_supabase_photos.py` runs the photo routes and the account deletion on the Supabase store against a fake of the Storage API in respx: the upload's path, headers and body, the download, the deletion of the old object after a replacement, the deletion of an item's object, the paged deletion of an account's objects, a failed upload, a failed commit, a missing object, and a deletion that deletes nothing.
- **What Docker costs locally: nothing.** Docker runs only the database, and `compose.yaml`, the tests and the evals stay as they are. The cloud differs in configuration: another `DATABASE_URL`, and `PHOTO_STORE=supabase` with its variables. Two alternatives were rejected: an S3-compatible store with MinIO in Compose, which adds a second container, an S3 client and keys to every developer machine; and Supabase Storage in development too, which needs the internet and a Supabase project for each developer and each test run.

## 7.2 The backend image

- **`backend/Dockerfile`:** `python:3.13-slim` and uv, both pinned by digest. It installs the locked dependencies without the dev group, then copies `app/`, `migrations/`, `alembic.ini`, `knowledge/` and `seed/`, compiles the bytecode, and runs as a user of its own. The command is uvicorn with the factory, on every interface of the container and Render's `PORT`.
- **`backend/.dockerignore`:** an allowlist. `.env`, `data/`, the tests, the evals, the caches and the documents never enter the build context.
- **Local development does not use the image.** The backend keeps running on the host with uv, and the image is built locally only to check the Dockerfile.
- **Check:** `docker build`, then the image against a throwaway Postgres container: the migrations through the image, the server, its health check, an account created through the API, and the memory of the running container.

## 7.3 The Blueprint

- **`render.yaml`** at the repository root, which Render reads when the author creates the Blueprint, and syncs on each push to `main`.
- **`saccus-api`:** a Docker Web Service in `frankfurt` on the smallest paid instance, `0.5c-512mb`, which never sleeps. `dockerfilePath` and `dockerContext` point at `backend/`. `healthCheckPath` is `/api/health`. `preDeployCommand` runs `alembic upgrade head`, then `python -m app.knowledge.ingest`, so a deploy migrates the database and makes the knowledge base match the library in the image; a failure keeps the old version running. It deploys on each push to `main` that touches `backend/`, the tests, the evals and the documents excepted.
- **`saccus`:** a Static Site, built with `cd frontend && npm ci --include=dev && npm run build` on a pinned Node version, published from `frontend/dist`, with every path rewritten to `/index.html`, immutable caching for `/assets/`, and `X-Content-Type-Options` and `Referrer-Policy` headers. It deploys on each push to `main` that touches `frontend/`, its tests and documents excepted.
- **Environment variables:** `PHOTO_STORE=supabase` and `SUPABASE_STORAGE_BUCKET=photos` in the file. `OPENROUTER_API_KEY`, `DATABASE_URL`, `POSTGRES_PASSWORD`, `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `CORS_ALLOWED_ORIGINS` and `VITE_API_BASE_URL` are marked `sync: false`: Render asks for them when the Blueprint is created, and the file never holds them. A Blueprint cannot pass one service's URL to another, so the author enters the two URLs by hand.
- **Not in the file:** a custom domain, previews per pull request, and the models, which keep their defaults from `app/config.py`.

## 7.4 The Supabase project

The author's steps, written out in [deployment.md](../deployment.md):

- A project in the EU, in Frankfurt, with a strong database password, which becomes `POSTGRES_PASSWORD`.
- The session pooler's connection string, on port 5432, because Render has no outbound IPv6 and the direct connection is IPv6-only. `DATABASE_URL` is `postgresql+asyncpg://postgres.<project ref>@<pooler host>:5432/postgres?ssl=require`, without the password.
- The `vector` extension. The first migration creates it with `CREATE EXTENSION IF NOT EXISTS vector`, and enabling it in the dashboard first is harmless.
- A private bucket `photos`, with a file size limit of 8 MiB and the four image types that the API accepts.
- The project's URL and its secret key, `sb_secret_…`, for `SUPABASE_URL` and `SUPABASE_SECRET_KEY`.

## 7.5 Documentation

- **[deployment.md](../deployment.md),** the runbook: what runs where and what it costs, the gates, the Supabase steps, the Render steps, the checks after the first deploy, the seed in the cloud, operations, and how to take everything down.
- **[ADR-0013](../adr/0013-render-and-supabase.md):** the two services, the store interface, and what stays as it was.
- **The `AGENTS.md` files:** the root file's project description, layout, architecture and secrets, with the Supabase key in the scan; the backend file's commands, code map and the binding rule; the frontend file's note on `VITE_API_BASE_URL`.
- **The READMEs:** the root's pointer to the runbook, the backend's configuration table and image, the frontend's cloud build.
- **[architecture.md](../architecture.md):** the components in both places, the photo store, and the section on going live.
- **[roadmap.md](../roadmap.md), [debt.md](../debt.md), [backlog.md](../backlog.md), [course.md](../course.md)** and the docs index: the stage, what the two blocking entries now block, and the deployment that the course does not require.

## 7.6 Going live

The author's checklist, in [deployment.md](../deployment.md#going-live): resolve or knowingly accept the two entries in [debt.md](../debt.md) that block a deployment, create the Supabase project and the Render Blueprint, enter the variables, watch the first deploy, run the checks, and seed a demo account if wanted. Nothing in this stage goes live by itself.

## Paid calls

None by the stage's work. The tests mock every request. In the cloud, the first deploy's ingestion embeds the library for under $0.001, and a seed account costs about $0.0002, both paid by the author's key when the author runs them.

## Commit sequence

Each step is pushed when it is done.

1. This plan, the ADR and the roadmap row.
2. The store interface with the directory store, and the callers on it. No behavior changes.
3. The Supabase store, its settings and its tests.
4. The backend image, checked locally against a throwaway database.
5. The Blueprint.
6. The runbook and the documents, and the Outcome below.

## Changes from the proposal

- **Local Docker stays as it is.** The author asked to keep it. The Dockerfile serves Render only, and `compose.yaml` runs only the database, as before.
- **Two origins rather than one.** Stage 6 sketched a reverse proxy that serves `frontend/dist` and routes `/api/*`. A Render Static Site and a Web Service are two origins, and the app supports that since Stage 1 through `VITE_API_BASE_URL` and `CORS_ALLOWED_ORIGINS`.
- **The ingestion runs before each deploy,** not by hand, because the library ships in the image and a deploy is when it can change.

## Known limits

- **Going live is gated.** The privacy terms (D3) and the abuse and spending limits still block a deployment beyond the author's machine ([debt.md](../debt.md)). The stage prepares; the author decides.
- **Supabase's Free plan pauses a project** after a week without database activity, and the app then fails until the author restores the project. It also has no automatic backups. The Pro plan removes both limits.
- **The smallest Render instance has 512 MB.** In the local check, the container ran in about 115 MB at rest, before any model call, and the image is about 450 MB. If a large photo or the agent needs more, `plan` in `render.yaml` moves it to `1c-2g`.
- **No Content Security Policy.** Stage 6 named one, with `connect-src` limited to the backend's origin, because the token sits in `localStorage`. Render's static site can set it in `render.yaml`, once the backend's URL is known.
- **The two URLs are entered by hand,** and a renamed service means updating `CORS_ALLOWED_ORIGINS` and rebuilding the site with the new `VITE_API_BASE_URL`.
- **One instance.** The backend runs as one container without a disk. A deploy replaces it after the health check, and the sessions in flight end.
- **The pooler bounds the connections** to about 15 on the smallest compute. The engine's default pool fits, with nothing to spare for a second backend.

## Acceptance criteria

- The backend runs unchanged on the author's machine: the suites pass, the database stays in Compose, and the photos stay files.
- With `PHOTO_STORE=supabase`, every photo operation goes to the bucket, and no file is written. The tests show it against a fake.
- `docker build` in `backend/` produces an image that migrates a database and serves the API.
- `render.yaml` describes the two services without a secret in it.
- The runbook takes the author from empty Render and Supabase accounts to a running app, with every value named, and says what still gates going live.
- The `AGENTS.md` files and the documents describe the repository as it is after the stage.

## Outcome

*(Written when the stage is done.)*
