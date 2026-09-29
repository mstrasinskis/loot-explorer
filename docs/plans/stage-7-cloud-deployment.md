# Stage 7 — Cloud deployment

**Status:** Done · **Depends on:** Stages 1–6 · **Decision:** [ADR-0013](../adr/0013-render-and-supabase.md)

*(On 2026-09-29 the author renamed the bucket from `photos` to `loot`, and `SUPABASE_STORAGE_BUCKET` defaults to `loot` since. The plan below keeps the old name.)*

## Goal

Prepare Loot Explorer to run in the cloud: the frontend and the backend on Render, the database and the photos in Supabase, with local development unchanged. The stage ends with the repository ready and a runbook, [deployment.md](../deployment.md), that takes the author from two empty accounts to a running app. Going live is the author's step, after the gates in [debt.md](../debt.md).

*(Planned on 2026-09-28, when the author decided the shape: a Render Static Site for the frontend; a paid Render Web Service in Frankfurt for the backend, one that never sleeps; Supabase Postgres with pgvector; the photos in Supabase Storage; the knowledge base's Markdown documents in the repository, shipped in the backend's build; a new database and an empty bucket, with no migration of existing data. The author also asked to keep the Docker setup for local development, and how much that complicates the solution. Section 7.1 answers: one interface with two implementations, and nothing else changes locally.)*

## Scope

- **The photo store (7.1):** the photo files behind an interface, with the directory of today for development and the tests, and a Supabase Storage bucket for the cloud.
- **The backend image (7.2):** `backend/Dockerfile`, the image that Render builds and runs, with the knowledge base and the seed inside.
- **The Blueprint (7.3):** `render.yaml`, the two Render services with their settings, and the environment variables that the author enters.
- **The Supabase project (7.4):** what the author creates in Supabase's dashboard, and which values go to Render.
- **Documentation (7.5):** the runbook, the ADR, and the documents that the deployment makes wrong: the `AGENTS.md` files, the READMEs, the architecture overview, the roadmap, the debt register and the course notes.
- **Going live (7.6):** the author's checklist, in the runbook. It is not this stage's work.
- **Out of scope:** migrating the catalogs on the author's machine; the limits of a public service and the privacy terms, which stay in [debt.md](../debt.md); a Content Security Policy; a custom domain; continuous integration; preview environments per pull request. *(The policy followed on 2026-09-29, after the stage, in `render.yaml`.)*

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

- **`backend/Dockerfile`:** `python:3.13-slim` and uv, both pinned by digest. It installs the locked dependencies without the dev group, then copies `app/`, `migrations/`, `alembic.ini`, `knowledge/` and `seed/`, compiles the bytecode, and runs as a user of its own, with the login shell and `~/.ssh` that Render's shell needs. The command is uvicorn with the factory, on every interface of the container and Render's `PORT`.
- **`backend/.dockerignore`:** an allowlist. `.env`, `data/`, the tests, the evals, the caches and the documents never enter the build context.
- **Local development does not use the image.** The backend keeps running on the host with uv, and the image is built locally only to check the Dockerfile.
- **Check:** `docker build`, then the image against a throwaway Postgres container: the migrations through the image, the server, its health check, an account created through the API, and the memory of the running container.

## 7.3 The Blueprint

- **`render.yaml`** at the repository root, which Render reads when the author creates the Blueprint, and syncs on each push to `main`.
- **`loot-explorer-api`:** a Docker Web Service in `frankfurt` on the smallest paid instance, `0.5c-512mb`, which never sleeps. `dockerfilePath` and `dockerContext` point at `backend/`. `healthCheckPath` is `/api/health`. `preDeployCommand` runs `alembic upgrade head`, then `python -m app.knowledge.ingest`, so a deploy migrates the database and makes the knowledge base match the library in the image; a failure keeps the old version running. It deploys on each push to `main` that touches `backend/`, the tests, the evals and the documents excepted. *(From 2026-09-29 it deploys only by hand: `autoDeployTrigger` is `off`. The same day, its first deploy failed: Render runs a Docker service's pre-deploy command without a shell, so `&&` reached Alembic as an argument. Since then, `backend/predeploy.sh` runs the two steps.)*
- **`loot-explorer`:** a Static Site, built with `cd frontend && npm ci --include=dev && npm run build` on a pinned Node version, published from `frontend/dist`, with every path rewritten to `/index.html`, immutable caching for `/assets/`, and `X-Content-Type-Options` and `Referrer-Policy` headers, and from 2026-09-29 a `Content-Security-Policy`. It deploys on each push to `main` that touches `frontend/`, its tests and documents excepted. *(From 2026-09-29 it deploys only by hand: `autoDeployTrigger` is `off`.)*
- **Environment variables:** `PHOTO_STORE=supabase` and `SUPABASE_STORAGE_BUCKET=photos` in the file. `OPENROUTER_API_KEY`, `DATABASE_URL`, `POSTGRES_PASSWORD`, `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `CORS_ALLOWED_ORIGINS` and `VITE_API_BASE_URL` are marked `sync: false`: Render asks for them when the Blueprint is created, and the file never holds them. A Blueprint cannot pass one service's URL to another, so the author enters the two URLs by hand.
- **Not in the file:** a custom domain, previews per pull request, and the models, which keep their defaults from `app/config.py`.

## 7.4 The Supabase project

The author's steps, written out in [deployment.md](../deployment.md):

- A project in the EU, in Frankfurt, with a strong database password, which becomes `POSTGRES_PASSWORD`.
- The session pooler's connection string, on port 5432, because Render has no outbound IPv6 and the direct connection is IPv6-only. `DATABASE_URL` is `postgresql+asyncpg://postgres.<project ref>@<pooler host>:5432/postgres?ssl=require`, without the password.
- The Data API closed: **Automatically expose new tables and functions** unchecked, the default for new projects since the end of May 2026, and **Enable Data API** off. The app never uses the REST and GraphQL endpoints that Supabase generates from the `public` schema, which holds its tables.
- The `vector` extension, left to the first migration, which creates it with `CREATE EXTENSION IF NOT EXISTS vector` in `public`, where the backup's restore expects it. Enabling it in the dashboard would put it in `extensions`.
- A private bucket `photos`, with a file size limit of 10 MB, above the API's own 8 MiB, and the four image types that the API accepts.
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
- **The Data API is closed.** Supabase generates REST and GraphQL endpoints from the `public` schema, which holds the app's tables. The runbook keeps new tables unexposed and turns the Data API off, and one of its checks confirms it from outside. *(On 2026-09-29, the go-live found that the new project's default privileges still gave the Data API's roles every new table, the unchecked option notwithstanding. The runbook now revokes them and checks what is left. On 2026-09-30 a migration also enabled row-level security on every table, with no policy.)*
- **The bucket's limit is 10 MB,** not 8 MiB: above the API's own limit, so the bucket never refuses a photo that the API accepted. *(On 2026-09-29, the dashboard turned out to count a MB as 1024² bytes, so 8 MB equals the API's limit, and the runbook asks for 8 MB or more.)*
- **The image's user has a login shell and `~/.ssh`,** which Render's shell and SSH need. The runbook loads the seed in that shell rather than from the author's machine, so the cloud's secrets stay in Render.

## Known limits

- **Going live is gated.** The privacy terms (D3), the abuse and spending limits and the missing Content Security Policy block going live ([debt.md](../debt.md)). The stage prepares; the author decides. *(On 2026-09-29 a shared sign-up password closed the cloud's sign-up, and Render generates it ([ADR-0014](../adr/0014-signup-password.md)). The abuse and spending limits now block only a sign-up open to strangers. The same day the site got its Content Security Policy, so D3 is the one gate left.)*
- **Supabase's Free plan pauses a project** after a week without database activity, and the app then fails until the author restores the project. It also has no automatic backups. The Pro plan removes both limits.
- **The smallest Render instance has 512 MB.** In the local check, the container ran in about 115 MB at rest, before any model call, and the image is about 450 MB. If a large photo or the agent needs more, `plan` in `render.yaml` moves it to `1c-2g`.
- **No Content Security Policy.** Stage 6 named one, with `connect-src` limited to the backend's origin, because the token sits in `localStorage`. Render's static site can set it in `render.yaml`, once the backend's URL is known. It blocked going live in [debt.md](../debt.md). *(Resolved on 2026-09-29: `render.yaml` sends the policy, and the runbook checks it.)*
- **The two URLs are entered by hand,** and a renamed service means updating `CORS_ALLOWED_ORIGINS` and rebuilding the site with the new `VITE_API_BASE_URL`. *(From 2026-09-29, the backend's URL is also in the policy's `connect-src` in `render.yaml`.)*
- **One instance.** The backend runs as one container without a disk. A deploy replaces it after the health check, and the sessions in flight end.
- **The pooler bounds the connections** to about 15 on the smallest compute. The engine's default pool fits, with nothing to spare for a second backend.
- **The photos have no backup.** Supabase's database backups hold only the objects' metadata, and the runbook's dump only the tables ([backlog](../backlog.md#backups-of-the-clouds-photos)).
- **The database's certificate is not verified.** `ssl=require` encrypts the connection without checking the server ([backlog](../backlog.md#verify-the-databases-certificate)).

## Acceptance criteria

- The backend runs unchanged on the author's machine: the suites pass, the database stays in Compose, and the photos stay files.
- With `PHOTO_STORE=supabase`, every photo operation goes to the bucket, and no file is written. The tests show it against a fake.
- `docker build` in `backend/` produces an image that migrates a database and serves the API.
- `render.yaml` describes the two services without a secret in it.
- The runbook takes the author from empty Render and Supabase accounts to a running app, with every value named, and says what still gates going live.
- The `AGENTS.md` files and the documents describe the repository as it is after the stage.

## Outcome

Done on 2026-09-28, in the commit sequence above, with three commits more: the photo test helpers moved to `tests/photos.py` before the Supabase store's tests used them, as a move of its own; a comment on why the Supabase store sends its key on two headers; and the image user's login shell and `~/.ssh`, for Render's shell.

- **The photo store:** `PhotoStore` with `DirectoryPhotoStore` and `SupabasePhotoStore`, `PHOTO_STORE` and the Supabase settings, and `tests/test_supabase_photos.py` against a fake of the Storage API. The existing photo and account tests run unchanged on the directory store.
- **The suites:** the backend's 643 tests passed on Postgres 18, with Ruff clean, and the whole suite also passed once on Postgres 17, in a copy of the backend. The frontend's code did not change. Its build passed as Render runs it, `npm ci --include=dev && npm run build` on Node 24.21.0, on the committed `frontend/` alone, with the backend's URL in the bundle.
- **The image:** about 450 MB, and it builds for amd64, Render's platform, where its imports run. Against throwaway Postgres 18 and 17 containers, the last with TLS on, as Supabase has: the migrations through the image, over `ssl=require` with the connections encrypted; the health check; an account through the API, and 401 without a token; about 115 MB at rest; the pre-deploy command, which fails without an OpenRouter key, as a deploy should; and the seed inside the image.
- **The backup:** the runbook's `pg_dump` and `pg_restore` between two throwaway Postgres 17 containers. The account, the revision and the six tables came back, and the dump also ran over TLS.
- **The Blueprint:** its fields match Render's Blueprint reference: the plan names, `buildFilter`, `preDeployCommand`, `autoDeployTrigger`, and the static site's routes and headers.
- **Not checked:** nothing ran against a real Render or Supabase account. The runbook's first run is its test, and its Supabase and Render steps follow the providers' documentation as of 2026-09-28.
- **Paid calls:** none. The tests mock every request, and the checks ran without an OpenRouter key.
- **Local development:** unchanged. `compose.yaml`, the tests and the evals are as before, and `PHOTO_STORE` defaults to `directory`.
- **The acceptance criteria:** met for the repository: the suites, the store's tests against the fake, the image check, the Blueprint without a secret, the runbook and the documents. The runbook's own criterion, from empty accounts to a running app, is met once the author has run it.
