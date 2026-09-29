# ADR-0013: Render and Supabase for the cloud deployment

**Status:** Accepted · 2026-09-28

This ADR adds two external services, as the [roadmap](../roadmap.md) requires for each one, and it is the ADR that [ADR-0007](0007-postgres-pgvector.md) asks for before a managed Postgres. It amends one point of [ADR-0008](0008-server-catalog.md): in the cloud, the photos are objects in a bucket rather than files. The rest of both ADRs stands, the browser rule of ADR-0007 included.

## Context

Until Stage 7 the app ran only on the author's machine: the backend bound to `127.0.0.1`, the database in a Docker container from `backend/compose.yaml`, and the photos in `PHOTO_DIR`. [Stage 6](../plans/stage-6-release.md) made no deployment and listed what one would need. On 2026-09-28 the author decided to prepare one, and chose its shape:

- **Render** for both applications: the frontend as a Static Site, the backend as a paid Web Service in Frankfurt, one that never sleeps.
- **Supabase** for the data: Postgres with pgvector for the catalog, and Supabase Storage for the photos.
- The knowledge base's Markdown documents stay in the repository and ship in the backend's build.
- A new database and an empty bucket. Nothing is migrated from the author's machine.
- Local development keeps its Docker setup.

Two facts about the providers shaped the decision:

- Render's services have no outbound IPv6, and a Supabase project's direct connection is IPv6-only without a paid add-on. Supabase's session pooler is IPv4 on every plan, keeps prepared statements working, which asyncpg relies on, and speaks plain Postgres.
- A Render Web Service has an ephemeral disk. A file written by one deploy is gone after the next, so the photos need object storage. Supabase Storage lives in the same project as the database, and its REST API is small enough to call with `httpx`.

## Decision

- **Render runs the two applications,** described by `render.yaml`, a Blueprint at the repository root:
  - `loot-explorer-api`, the backend: a Docker Web Service in Frankfurt, built from `backend/Dockerfile`, with `/api/health` as its health check. Before each deploy it runs the migrations and the knowledge-base ingestion, so the library in the image is what the assistant searches. A failure keeps the old version running.
  - `loot-explorer`, the frontend: a Static Site built from `frontend/` with `npm run build`, with every path rewritten to `index.html`.
  - Both deploy from `main` on each push that touches their directory. Secrets and the two URLs are entered in Render's dashboard, never in the file. *(From 2026-09-29, `autoDeployTrigger` is `off`: neither deploys on a push, and the author deploys each by hand.)*
- **Supabase holds the data,** in one project in the EU:
  - The backend connects to Postgres through the session pooler, on port 5432 with `ssl=require`, as the plain Postgres that ADR-0007 assumes. `DATABASE_URL` holds no password, and `POSTGRES_PASSWORD` holds the project's database password, as on the author's machine.
  - The photos are objects in a private bucket, under `<account id>/<random name>.<ext>`, the layout of `PHOTO_DIR`. The backend reaches them with the project's secret key, which lives only in the backend's environment.
  - The browser rule stands: the frontend calls only our API. It never sees the bucket, the key or Supabase, and the API serves each photo as before.
- **The photos go through a store interface.** `PhotoStore` in `backend/app/catalog/photos.py` has two implementations: `DirectoryPhotoStore`, the files in `PHOTO_DIR`, for development and the tests, and `SupabasePhotoStore`, the bucket, for the cloud. `PHOTO_STORE` chooses one. The service functions, the seed and the evals take a store and never a path.
- **Local development does not change.** Docker runs only the database, from `compose.yaml`, the tests start the same image with testcontainers, and the backend runs on the host with uv, as before. `backend/Dockerfile` is for Render; nothing local needs it.
- **The cloud differs from the author's machine only in configuration.** The same code reads `DATABASE_URL`, `POSTGRES_PASSWORD`, `PHOTO_STORE`, the Supabase variables and `CORS_ALLOWED_ORIGINS` from the environment. The image binds to every interface of its container, which only Render's proxy reaches.
- **Two origins.** The frontend is built with `VITE_API_BASE_URL`, the backend's URL, and the backend lists the frontend's origin in `CORS_ALLOWED_ORIGINS`. There is no reverse proxy: the CORS setup of Stage 1 was made for this.
- **Going live is the author's step,** gated by [debt.md](../debt.md): the privacy terms (D3) and the abuse and spending limits block a deployment beyond the author's machine until they are resolved, or until the author accepts them knowingly. This ADR and [Stage 7](../plans/stage-7-cloud-deployment.md) prepare the deployment; [deployment.md](../deployment.md) is the runbook. *(From 2026-09-29 the cloud's sign-up needs a shared password, which Render generates, so the abuse and spending limits block only a sign-up open to strangers ([ADR-0014](0014-signup-password.md)). The same day the site got its Content Security Policy, and D3 is the one gate left.)*

## Consequences

- **Costs:** Render's smallest paid instance, and Supabase's Free plan to begin with. On the Free plan, Supabase pauses a project after a week without database activity, and the app then fails until the author restores it in the dashboard; the Pro plan does not pause, and adds daily backups. The Free plan has no automatic backups: a backup is `pg_dump` through the pooler plus a download of the bucket. *(When the stage ended, the dump was checked locally, and nothing downloads the bucket yet: the [backlog](../backlog.md#backups-of-the-clouds-photos) holds it.)*
- **Secrets move to the providers' dashboards.** Render holds the OpenRouter key, the database password and the Supabase secret key. The repository's secret scan also finds a Supabase secret key.
- **Supabase's key on the backend bypasses the bucket's policies.** That is the intent: authorization stays in the backend ([ADR-0006](0006-token-accounts.md)), and the bucket is private.
- **Deleting an account lists the bucket.** The directory store removes a directory; the Supabase store lists the account's prefix and deletes what it finds, page by page. A failed deletion after the commit leaves orphaned objects, as it left orphaned files.
- **Two Postgres versions.** Supabase runs Postgres 17 and the container Postgres 18. The migrations are plain SQL that both run, and the tests run on 18 only. *(Before the stage ended, the whole suite also passed once on Postgres 17, and the image migrated a Postgres 17 over TLS.)*
- **The pooler bounds the connections.** In session mode each client connection holds a server connection, and the smallest compute allows about 15 of them. The engine's default pool opens at most 15, and the pre-deploy command a few more for a moment.
- **Render's proxy** ends a response after 100 minutes and serves the site from its CDN. The assistant's 90-second runs and the recognition's 60-second deadline fit easily.
- **The tests never reach Supabase.** The Supabase store is tested against a fake of the Storage API with respx, and the real bucket is exercised only by the go-live checklist.
- **The Content Security Policy** that Stage 6 named is still missing. Render's static site can set headers, and `connect-src` would name the backend's origin. It waits with the other go-live gates. *(Added on 2026-09-29: `render.yaml` sends it for every path of the site, with `connect-src` limited to the site's own origin and the backend's, and inline styles allowed, because Radix injects `<style>` elements.)*
- **Supabase's Data API** serves the `public` schema, which holds the app's tables, to Supabase's own roles, `anon` and `authenticated`. *(Added on 2026-09-30: the go-live found that a new project's default privileges grant those roles every new table. The runbook turns the Data API off and revokes those privileges, and a migration enables row-level security on every table, with no policy, so that a grant alone still shows those roles no row. The backend owns the tables and bypasses it.)*
