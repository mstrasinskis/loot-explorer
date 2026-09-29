# Deployment

This runbook takes the author from empty Render and Supabase accounts to Loot Explorer in the cloud: the frontend and the backend on Render, the database and the photos in Supabase ([ADR-0013](adr/0013-render-and-supabase.md), [Stage 7](plans/stage-7-cloud-deployment.md)). Local development does not change ([Local development](#local-development)).

**What was checked, and what was not:** the image, the migrations over TLS, the pre-deploy command, the seed in the image and the backup commands ran locally against throwaway Postgres 17 and 18 containers, and the Supabase photo store runs in the tests against a fake of the Storage API. The sign-up password and the Content Security Policy were checked too, with the image and the built site in a browser. No step has run against a real Render or Supabase account yet. The first run of this runbook is also its test.

## What runs where

| Part | Where | Cost |
|------|-------|------|
| Frontend | Render Static Site `loot-explorer`, built from `frontend/` | Free |
| Backend | Render Web Service `loot-explorer-api`, the image from `backend/Dockerfile`, in Frankfurt, on the smallest paid instance, `0.5c-512mb`, which never sleeps | The only paid part on Render, by the month |
| Database | Supabase Postgres with pgvector, reached through the session pooler | Supabase's Free plan to begin with |
| Photos | Supabase Storage, a private bucket `loot` | Included in the Supabase plan |
| Models | OpenRouter, called only by the backend | Per call, on the cloud's own key |

- `render.yaml` at the repository root describes the two Render services, both built from `main`. A push deploys neither, because `autoDeployTrigger` is `off`: the author deploys each service by hand ([Operations](#operations)). Only a push that changes `render.yaml` can deploy by itself, when the Blueprint's sync redeploys the services whose settings changed.
- Before each deploy, the backend runs `backend/predeploy.sh`: `alembic upgrade head`, then `python -m app.knowledge.ingest`, so the database is migrated and the knowledge base matches the library in the image. A failure keeps the old version running.
- The browser talks only to the backend. It never sees Supabase, the bucket or a key ([ADR-0007](adr/0007-postgres-pgvector.md)).

## Going live

The Blueprint gives both services public URLs on `onrender.com`. Only a request with the [sign-up password](#the-sign-up-password) creates an account there, and everyone with an account can store photos and spend the OpenRouter key's credits. So, before the first deploy:

1. **The gates in [debt.md](debt.md).** One entry blocks going live: the [privacy and legal terms (D3)](debt.md#privacy-and-legal-terms-d3). Resolve it, or accept it knowingly for a private trial. Until it is resolved, the cloud holds synthetic data only. The [abuse and spending limits](debt.md#abuse-and-spending-limits) block only a sign-up open to strangers: the sign-up password keeps it closed, and it goes only to people whom the author trusts with the credits.
2. **A key of its own.** Create an OpenRouter key for the cloud, with a credit limit, so that the cloud's spending is capped and shows apart from local development. The limit is the only cap on spending that the app has.
3. **The branch.** Render builds `main`, which holds Stage 7 since the merge of 2026-09-29. The author pushes it to GitHub. A later push goes live only when the author deploys it, or when it changes `render.yaml` ([Operations](#operations)).
4. **Then, in this order:** [Supabase](#supabase), [Render](#render), and the [checks](#checks).

## Supabase

1. **The project.** In the Supabase dashboard, create a new project:
   - **Name:** `loot-explorer`.
   - **Database password:** a generated one, kept in a password manager. It becomes `POSTGRES_PASSWORD`, and it never goes into `DATABASE_URL`.
   - **Region:** Central EU (Frankfurt), next to the backend.
   - **Automatically expose new tables and functions:** make sure it is unchecked, the default for new projects since the end of May 2026. The app never uses Supabase's Data API, the REST and GraphQL endpoints that Supabase generates from the tables. Unchecked, the tables that the migrations create get no grants for the Data API's roles.
2. **The Data API.** In the Data API integration overview, turn **Enable Data API** off. None of the app's requests use it. Storage is a service of its own, and the photo check below shows that it still works.
3. **The `vector` extension:** do nothing. The first migration creates it in the `public` schema, where the [restore](#backups) expects it. Enabling it in the dashboard would put it in the `extensions` schema instead.
4. **The database URL.** Press **Connect** at the top of the dashboard, and choose the **Session pooler**, on port 5432. The direct connection is IPv6 only, and Render has no outbound IPv6. The connection string that Supabase shows holds a password placeholder; take only its host from it. `DATABASE_URL` is then:

   ```text
   postgresql+asyncpg://postgres.<project ref>@<pooler host>:5432/postgres?ssl=require
   ```

   - The scheme names the driver, `asyncpg`. The user is `postgres.<project ref>`, as the pooler requires.
   - There is no password: the backend refuses a URL with one, and adds `POSTGRES_PASSWORD` itself.
   - `ssl=require` encrypts the connection, and the backend refuses to connect without encryption. It does not verify the server's certificate, which the [backlog](backlog.md#verify-the-databases-certificate) holds.
5. **The bucket.** Under Storage, create a new bucket:
   - **Name:** `loot`. The Blueprint sets `SUPABASE_STORAGE_BUCKET=loot`.
   - **Public bucket:** off.
   - **File size limit:** 10 MB. The API caps an upload at 8 MiB itself, so the bucket never refuses a photo that the API accepted.
   - **Allowed MIME types:** `image/jpeg, image/png, image/gif, image/webp`, the four types that the API accepts.
   - **Policies:** none. The backend's secret key bypasses them, and no other role gets access.
6. **The key and the URL.**
   - Under Settings, API Keys, create a secret key named `render`, for the backend alone, so that it can be revoked alone. It starts with `sb_secret_`, and becomes `SUPABASE_SECRET_KEY`. It reaches the bucket past its policies, so it follows the rules of the OpenRouter key: never in the repository, a log or a message.
   - `SUPABASE_URL` is `https://<project ref>.supabase.co`. The project ref is in the dashboard's address, `supabase.com/dashboard/project/<project ref>`.

## Render

1. **The Blueprint.** In the Render dashboard, choose **New**, then **Blueprint**. Connect the GitHub account, and give Render's GitHub app access to the repository. Choose the repository and the branch `main`. Render reads `render.yaml` and lists two services, `loot-explorer-api` and `loot-explorer`.
2. **The values.** Render asks for the values that `render.yaml` marks `sync: false`. It asks only this once: a variable added to the file later is entered in the dashboard. Render sets `SIGNUP_PASSWORD` itself, because the file marks it `generateValue`: a random value, whenever the variable does not exist yet, on a later sync too ([the sign-up password](#the-sign-up-password)).

   | Variable | Service | Value |
   |----------|---------|-------|
   | `OPENROUTER_API_KEY` | `loot-explorer-api` | The cloud's OpenRouter key |
   | `DATABASE_URL` | `loot-explorer-api` | The session pooler's URL from the Supabase steps, without a password |
   | `POSTGRES_PASSWORD` | `loot-explorer-api` | The project's database password |
   | `SUPABASE_URL` | `loot-explorer-api` | `https://<project ref>.supabase.co` |
   | `SUPABASE_SECRET_KEY` | `loot-explorer-api` | The secret key named `render` |
   | `CORS_ALLOWED_ORIGINS` | `loot-explorer-api` | The site's origin: `https://loot-explorer.onrender.com` |
   | `VITE_API_BASE_URL` | `loot-explorer` | The backend's URL: `https://loot-explorer-api.onrender.com` |

   Each of the last two is the other service's URL, without a trailing slash. A Blueprint cannot pass one service's URL to another, so they are typed by hand. `VITE_API_BASE_URL` is bundled into the public site, which is fine for a URL and never for a secret.
3. **Apply.** Render creates both services and deploys them.
   - `loot-explorer-api` builds the image, runs the pre-deploy command, and starts. It takes traffic once `/api/health` answers. The first ingestion embeds the library for under $0.001.
   - `loot-explorer` runs `npm ci --include=dev && npm run build` in `frontend/` on Node 24, and publishes `frontend/dist`. Every path that is not a file serves `index.html`. Every response carries the headers of `render.yaml`, the Content Security Policy among them.
4. **The URLs.** Each service's page shows its URL. If a name was taken, Render adds a suffix to it. Then correct the two values: `CORS_ALLOWED_ORIGINS` on `loot-explorer-api` and `VITE_API_BASE_URL` on `loot-explorer`, under each service's Environment. Deploy both again. The site must be rebuilt, because the URL is bundled into it.
   - The backend's URL is in `render.yaml` too, in the `connect-src` of the site's Content Security Policy. Correct it there as well, and push it to `main` before the site's new deploy: the push syncs the Blueprint, which gives the site the new header. The [policy check](#checks) shows whether it did. Until then, the browser blocks every request to the backend, the start screen says it can't reach the Loot Explorer server, and the browser's console names `connect-src`.
5. **A failed deploy.** The deploy's log says why. The previous version keeps running, and on the first deploy there is none. The likely causes:
   - `Embedding failed, so the ingestion stopped: OPENROUTER_API_KEY is not set.` The key is missing on `loot-explorer-api`.
   - A connection error from Alembic, before the ingestion: `DATABASE_URL` or `POSTGRES_PASSWORD` is wrong, or the Supabase project is paused.
   - `RuntimeError: PHOTO_STORE=supabase needs SUPABASE_URL and SUPABASE_SECRET_KEY.` The server does not start, and the health check fails.
   - A wrong `SUPABASE_URL`, key or bucket shows only when a photo is stored or read. The request fails with 500, and the log has the status that Storage answered, such as `Supabase Storage answered 401 to the upload of a photo.` The message never holds a path or a key.
   - `1 validation error for Settings`, then `signup_password`, from the pre-deploy command: a value of the author's own is shorter than 16 characters, longer than 128, or starts or ends with whitespace. The message never quotes the value.

### The sign-up password

The cloud creates an account only for a request that carries the sign-up password ([ADR-0014](adr/0014-signup-password.md)). It follows the rules of the OpenRouter key: never in the repository, a log, an issue or a public message.

- **Where it is:** in the Environment of `loot-explorer-api`, as `SIGNUP_PASSWORD`. Render generated it with the Blueprint, a random 256-bit value in base64.
- **Who gets it:** only people whom the author trusts with the key's credits, such as the course's reviewers, through a private channel. Everyone who has it can create catalogs and spend the credits, and a catalog made with it cannot be told from the author's own.
- **How it is used:** **Create a new catalog** on the start screen asks for it after the server refuses the first try. The [seed command](#a-seed-catalog-in-the-cloud) needs none.
- **A value of the author's own,** such as one that is easier to pass on, replaces it in the Environment: 16 to 128 characters, without whitespace at either end, or the backend does not start. Nothing limits the guesses, so a common phrase is weak even at that length. A generated one is out of reach:

  ```bash
  openssl rand -base64 24
  ```

- **A new value** stops the sign-ups with the old one from the next deploy on. The accounts made with the old one keep working ([Operations](#operations)).

## Checks

After the first deploy, in this order. Together they spend about three cents of OpenRouter credits, nearly all of it the recognition.

1. **The health check.**

   ```bash
   curl https://loot-explorer-api.onrender.com/api/health
   ```

   It prints `{"status":"ok"}`.
2. **Sign-up is closed.** A request without the sign-up password creates no account:

   ```bash
   curl -i -X POST -H 'X-Requested-With: loot-explorer' https://loot-explorer-api.onrender.com/api/accounts
   ```

   It answers `403`, with the code `invalid_signup_password` in its body.
3. **The Data API is closed.** With the project's publishable key, `sb_publishable_…`, from Settings, API Keys, which is meant for browsers and is no secret, this request must answer with an error, never with rows:

   ```bash
   curl -i 'https://<project ref>.supabase.co/rest/v1/accounts?select=id' -H 'apikey: <publishable key>'
   ```

4. **The site's policy.**

   ```bash
   curl -sI https://loot-explorer.onrender.com/ | grep -i content-security-policy
   ```

   It prints the policy of `render.yaml`, whose `connect-src` names the backend's URL.
5. **The site.** Open `https://loot-explorer.onrender.com` and choose **Create a new catalog**. The start screen asks for the sign-up password: enter the one from the Environment of `loot-explorer-api`. The app shows the new token once. From here on, the browser's console shows no Content Security Policy violation.
6. **A photo.** Press **+** and pick `backend/evals/recognition/images/demo-clothing-01.jpg` from the repository. The recognition takes about half a minute and costs about 2.6 cents. Save two items. In Supabase, under Storage, the bucket `loot` now holds one folder, named by the account's ID, with one object per saved item. Ask the assistant **"What is in my catalog?"** and open an item from its card: its photo comes from the bucket, through the backend.
7. **The knowledge base.** Ask the assistant **"How do I wash my wool sweater?"** The answer has a **Source** line from the library, which shows that the ingestion ran.
8. **Deletion.** In Settings, delete the catalog. The start screen comes back, and the folder is gone from the bucket.
9. **The logs.** Open the Logs of `loot-explorer-api`. Each request has one JSON line, with no token, no account ID, no photo and no sign-up password ([backend README](../backend/README.md#logs)). The refusal of step 2 has `"error_code": "invalid_signup_password"`.

## A seed catalog in the cloud

Optional, for a demonstration with the 56 synthetic items of `backend/seed/`. Open the **Shell** of `loot-explorer-api`, which a paid instance has, and run:

```bash
python -m app.seed
```

It creates an account, uploads the 8 seed photos to the bucket, embeds the items for about $0.0002, and prints the account's token. It needs no sign-up password, because it creates the account through the service functions rather than the API. Choose **I have a token** on the start screen and paste it. Each run creates another account, and deleting the catalog in Settings removes it.

## Operations

- **Deploys are manual,** because `autoDeployTrigger` is `off` for both services. After a push to `main`, choose **Manual Deploy**, then **Deploy latest commit**, in the page of each service that the push changed: `loot-explorer-api` for `backend/`, and `loot-explorer` for `frontend/`. When both changed, deploy `loot-explorer-api` first, because the new site may call what only the new backend has.
  - A push that changes `render.yaml` syncs the Blueprint, which can deploy the services whose settings changed, at that commit. So push such a change when `main` is ready to go live, and look at the services' Events before deploying them again.
- **Settings:** each service's Environment holds its variables. A change needs a deploy, and a change to `VITE_API_BASE_URL` a rebuild of the site and the same origin in the policy's `connect-src` in `render.yaml`.
- **Logs:** each service's Logs. The backend's lines are the JSON lines that the [backend README](../backend/README.md#logs) describes, with the request ID of the `X-Request-ID` header.
- **Memory:** in the local check, the container ran in about 115 MB at rest, before any model call. If the service's metrics near 512 MB, set `plan: 1c-2g` in `render.yaml` and push.
- **Rotating a secret.** Deploy `loot-explorer-api` after each change.
  - **OpenRouter key:** create a new key, set `OPENROUTER_API_KEY`, deploy, then delete the old key at OpenRouter.
  - **Supabase secret key:** create a new secret key, set `SUPABASE_SECRET_KEY`, deploy, then delete the old key under Settings, API Keys.
  - **Database password:** reset it in Supabase's database settings, set `POSTGRES_PASSWORD`, and deploy. Until the deploy, new connections fail.
  - **Sign-up password:** set a new `SIGNUP_PASSWORD`, such as one from `openssl rand -base64 24`, and deploy. From then on, only the new one creates accounts. Every account made with the old one keeps working, because the password opens only sign-up.
  - **An account token** cannot be rotated. The answer to a leaked token is to delete the catalog in Settings and start a new one ([ADR-0006](adr/0006-token-accounts.md)).
- **The Free plan pauses a project** after a week without database activity. The health check never queries the database, so Render's checks do not keep the project awake. While it is paused, every request that needs the database fails, until the author restores the project in Supabase's dashboard. The Pro plan never pauses.
- **The pooler bounds the connections** to about 15 on the smallest compute. The backend's pool opens at most 15, and a deploy's pre-deploy command a few more for a moment. A second backend instance would need a larger compute.

### Backups

The Free plan takes no backups, and the Pro plan keeps daily database backups for 7 days. Either way, a backup of the database is a dump through the session pooler. The dump holds every account, and restoring it brings each back, an account deleted after the dump included, with a token that works again ([architecture.md](architecture.md#accounts-and-backups)). Keep it outside the repository.

`pg_dump` from the pinned image of `backend/compose.yaml` is version 18, which reads the older servers too. `--table='public.*'` takes the app's tables and nothing of Supabase's own schemas. `read` takes the password without echoing it, so it never appears on the command line or in the shell history:

```bash
read -rs PGPASSWORD && export PGPASSWORD
docker run --rm -e PGPASSWORD pgvector/pgvector:0.8.6-pg18@sha256:2ba9ca5f2e7daa0f0e7723cba1ee9167bab54efd3640516a44ac1a928dd67e7a pg_dump --format=custom --table='public.*' --no-owner --no-privileges "host=<pooler host> port=5432 dbname=postgres user=postgres.<project ref> sslmode=require" > ~/loot-explorer-cloud.dump
unset PGPASSWORD
```

A restore goes into an empty database, such as a new project made with the steps above, before any deploy. Create the extension first, in the SQL editor, or with `psql` elsewhere, because the dump holds the tables but not the extension:

```sql
create extension vector schema public;
```

Then restore, again with `PGPASSWORD` set, and skip the migrations, because the dump holds the schema and its revision:

```bash
docker run --rm -i -e PGPASSWORD pgvector/pgvector:0.8.6-pg18@sha256:2ba9ca5f2e7daa0f0e7723cba1ee9167bab54efd3640516a44ac1a928dd67e7a pg_restore --no-owner --no-privileges --exit-on-error --dbname "host=<pooler host> port=5432 dbname=postgres user=postgres.<project ref> sslmode=require" < ~/loot-explorer-cloud.dump
```

Both commands ran locally, between throwaway Postgres 17 containers, and the dump ran over TLS as well. Neither has run against Supabase. **The photos have no backup:** Supabase's database backups do not hold the bucket's objects, and nothing here downloads them. The [backlog](backlog.md#backups-of-the-clouds-photos) holds that work.

## Local development

Nothing changes. Docker runs only the database, from `backend/compose.yaml`. The backend runs on the host with uv, bound to `127.0.0.1`, with the photos as files in `PHOTO_DIR`, and the tests start their own database. `PHOTO_STORE` stays `directory`, its default, and nothing local needs Render or Supabase. The image is for Render. `docker build` checks it, as the [backend README](../backend/README.md#image) describes.

## Taking it down

1. **A backup,** if the data matters: the [dump](#backups) above.
2. **Render:** first disconnect the Blueprint, under its settings. Its services stay, and Render no longer recreates them: a deleted service that a Blueprint still manages comes back on its next sync. Then delete both services, each under its Settings. The billing of `loot-explorer-api` stops with it.
3. **Supabase:** delete the project under its general settings. The database and the bucket go with it, and cannot be restored.
4. **OpenRouter:** delete the cloud's key.

The repository keeps `render.yaml`. A new Blueprint from it starts over.
