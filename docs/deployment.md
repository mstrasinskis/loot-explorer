# Deployment

This runbook takes the author from empty Render and Supabase accounts to Minifull in the cloud: the frontend and the backend on Render, the database and the photos in Supabase ([ADR-0013](adr/0013-render-and-supabase.md)). Local development does not change ([Local development](#local-development)).

**What was checked, and what was not:** the image, the migrations over TLS, the pre-deploy command, the seed in the image and the backup commands ran locally against throwaway Postgres 17 and 18 containers, and the Supabase photo store runs in the tests against a fake of the Storage API. The sign-up password and the Content Security Policy were checked too, with the image and the built site in a browser. On 2026-09-29 and 2026-09-30 the author ran it against real Render and Supabase accounts, through every check below, and the steps that did not hold were corrected. The backups have not run against Supabase yet, and the passkey check has not run in the cloud.

## What runs where

| Part | Where | Cost |
|------|-------|------|
| Frontend | Render Static Site `loot-explorer`, built from `frontend/` | Free |
| Backend | Render Web Service `loot-explorer-api`, the image from `backend/Dockerfile`, in Frankfurt, on the smallest paid instance, `0.5c-512mb`, which never sleeps | The only paid part on Render, by the month |
| Database | Supabase Postgres with pgvector, reached through the session pooler | Supabase's Free plan to begin with |
| Photos | Supabase Storage, a private bucket `loot` | Included in the Supabase plan |
| Models | OpenRouter, called only by the backend | Per call, on the cloud's own key |
| Weather | Open-Meteo, called only by the backend, with no key and no setting | Free, for non-commercial use |

- `render.yaml` at the repository root describes the two Render services, both built from `main`. A push deploys neither, because `autoDeployTrigger` is `off`: the author deploys each service by hand ([Operations](#operations)). Only a push that changes `render.yaml` can deploy by itself, when the Blueprint's sync redeploys the services whose settings changed.
- Before each deploy, the backend runs `backend/predeploy.sh`: `alembic upgrade head`, then `python -m app.knowledge.ingest`, so the database is migrated and the knowledge base matches the library in the image. A failure keeps the old version running.
- The browser talks only to the backend. It never sees Supabase, the bucket or a key ([ADR-0007](adr/0007-postgres-pgvector.md)).

## Going live

The Blueprint gives both services public URLs on `onrender.com`. Only a request with the [sign-up password](#the-sign-up-password) creates an account there, and everyone with an account can store photos and spend the OpenRouter key's credits. So, before the first deploy:

1. **The gates in [backlog.md](backlog.md#gates).** One entry blocks going live: the [privacy and legal terms (D3)](backlog.md#privacy-and-legal-terms-d3). Resolve it, or accept it knowingly for a private trial. Until it is resolved, the cloud holds synthetic data only. The [abuse and spending limits](backlog.md#abuse-and-spending-limits) block only a sign-up open to strangers: the sign-up password keeps it closed, and it goes only to people whom the author trusts with the credits.
2. **A key of its own.** Create an OpenRouter key for the cloud, with a credit limit, so that the cloud's spending is capped and shows apart from local development. The limit is the only cap on spending that the app has.
3. **The branch.** Render builds `main`, which holds Stage 7 since the merge of 2026-09-29. The author pushes it to GitHub. A later push goes live only when the author deploys it, or when it changes `render.yaml` ([Operations](#operations)).
4. **Then, in this order:** [Supabase](#supabase), [Render](#render), and the [checks](#checks).

## Supabase

1. **The project.** In the Supabase dashboard, create a new project:
   - **Name:** `loot-explorer`, or any other: the code never uses it.
   - **Database password:** a generated one, kept in a password manager. It becomes `POSTGRES_PASSWORD`, and it never goes into `DATABASE_URL`.
   - **Region:** Central EU (Frankfurt), next to the backend.
   - **Automatically expose new tables and functions:** make sure it is unchecked, the default for new projects since the end of May 2026. The app never uses Supabase's Data API, the REST and GraphQL endpoints that Supabase generates from the tables. Unchecked is not enough, though: on 2026-09-29 the new project's default privileges still gave the Data API's roles every table to come, so step 3 takes them back.
2. **The Data API.** In the Data API integration overview, turn **Enable Data API** off, unless it is off already, as it is for a project created without it. None of the app's requests use it. Storage is a service of its own, and the photo check below shows that it still works. While the Data API is off, its endpoints answer `503` with the code `PGRST002`.
3. **The default privileges.** In the SQL editor, take back what each new table and sequence in `public` would grant to the Data API's roles, then look at what is left:

   ```sql
   alter default privileges for role postgres in schema public revoke all on tables from anon, authenticated;
   alter default privileges for role postgres in schema public revoke all on sequences from anon, authenticated;
   select defaclobjtype, defaclacl from pg_default_acl where defaclnamespace = 'public'::regnamespace;
   ```

   The rows of `r`, the tables, and `S`, the sequences, must name only `postgres` and `service_role`. The row of `f`, the functions, may still name `anon` and `authenticated`. That grants nothing new, because every role may call a function by default. The migrations add a second lock: every table has row-level security, with no policy, so a grant alone shows these roles no row.
4. **The `vector` extension:** do nothing, and do not enable it under Database, Extensions. The first migration creates it in the `public` schema, where the [restore](#backups) expects it, and the dashboard would put it in the `extensions` schema instead. If it is there already, drop it in the SQL editor before the first deploy, with `drop extension vector;`.
5. **The database URL.** Press **Connect** at the top of the dashboard, and choose the **Session pooler**, on port 5432. The direct connection is IPv6 only, and Render has no outbound IPv6. The connection string that Supabase shows holds a password placeholder; take only its host from it. `DATABASE_URL` is then:

   ```text
   postgresql+asyncpg://postgres.<project ref>@<pooler host>:5432/postgres?ssl=require
   ```

   - The scheme names the driver, `asyncpg`. The user is `postgres.<project ref>`, as the pooler requires.
   - There is no password: the backend refuses a URL with one, and adds `POSTGRES_PASSWORD` itself.
   - `ssl=require` encrypts the connection, and the backend refuses to connect without encryption. It does not verify the server's certificate, which the [backlog](backlog.md#verify-the-databases-certificate) holds.

   Check the host, the user and the password now, rather than in a failed deploy. The `psql` of the image that the [backups](#backups) use asks for the password:

   ```bash
   docker run --rm -it pgvector/pgvector:0.8.6-pg18@sha256:2ba9ca5f2e7daa0f0e7723cba1ee9167bab54efd3640516a44ac1a928dd67e7a psql "host=<pooler host> port=5432 dbname=postgres user=postgres.<project ref> sslmode=require"
   ```

   `\conninfo` then shows the pooler's host and TLS.
6. **The bucket.** Under Storage, create a new bucket:
   - **Name:** `loot`. The Blueprint sets `SUPABASE_STORAGE_BUCKET=loot`.
   - **Public bucket:** off.
   - **File size limit:** 9 MB or more. The dashboard counts a MB as 1024² bytes. The API's own cap on an upload is 8 MiB, and the bucket stores the photo sealed by its account's key, 29 bytes longer, so the bucket never refuses a photo that the API accepted.
   - **Allowed MIME types:** `application/octet-stream`, the one type that the backend uploads: every object is a sealed photo, which no one can view without its account's token.
   - **Policies:** none. The backend's secret key bypasses them, and no other role gets access.
   - **S3:** in Storage's settings, turn **S3 protocol connection** off. It is on by default, the backend never uses it, and S3 access keys would be another way into the bucket.
7. **The key and the URL.**
   - Under Settings, API Keys, create a secret key named `render`, for the backend alone, so that it can be revoked alone. It starts with `sb_secret_`, and becomes `SUPABASE_SECRET_KEY`. It reaches the bucket past its policies, so it follows the rules of the OpenRouter key: never in the repository, a log or a message.
   - `SUPABASE_URL` is `https://<project ref>.supabase.co`. The project ref is in the dashboard's address, `supabase.com/dashboard/project/<project ref>`.
   - Check the key against the bucket. `read` takes the key without echoing it, and `printf`, a shell builtin, hands it to curl, so it never appears on a command line:

     ```bash
     read -rs SUPABASE_SECRET_KEY
     printf 'apikey: %s\nAuthorization: Bearer %s\n' "$SUPABASE_SECRET_KEY" "$SUPABASE_SECRET_KEY" | curl -sS -H @- https://<project ref>.supabase.co/storage/v1/bucket/loot
     unset SUPABASE_SECRET_KEY
     ```

     It prints the bucket, with `"public":false`, the size limit in bytes and the one type.

## Render

1. **The Blueprint.** In the Render dashboard, choose **New**, then **Blueprint**. Connect the GitHub account, and give Render's GitHub app access to this repository alone. Choose the repository and the branch `main`. Render reads `render.yaml` and lists two services, `loot-explorer-api` and `loot-explorer`.
2. **The values.** Render asks for the values that `render.yaml` marks `sync: false`. It asks only this once: a variable added to the file later is entered in the dashboard. Render sets `SIGNUP_PASSWORD` itself, because the file marks it `generateValue`: a random value, whenever the variable does not exist yet, on a later sync too ([the sign-up password](#the-sign-up-password)).

   | Variable | Service | Value |
   |----------|---------|-------|
   | `OPENROUTER_API_KEY` | `loot-explorer-api` | The cloud's OpenRouter key |
   | `DATABASE_URL` | `loot-explorer-api` | The session pooler's URL from the Supabase steps, without a password |
   | `POSTGRES_PASSWORD` | `loot-explorer-api` | The project's database password |
   | `SUPABASE_URL` | `loot-explorer-api` | `https://<project ref>.supabase.co` |
   | `SUPABASE_SECRET_KEY` | `loot-explorer-api` | The secret key named `render` |
   | `CORS_ALLOWED_ORIGINS` | `loot-explorer-api` | The site's origin: `https://loot-explorer.onrender.com` |
   | `PASSKEY_RP_ID` | `loot-explorer-api` | The site's host, without a scheme: `loot-explorer.onrender.com` |
   | `VITE_API_BASE_URL` | `loot-explorer` | The backend's URL: `https://loot-explorer-api.onrender.com` |

   `CORS_ALLOWED_ORIGINS` and `VITE_API_BASE_URL` are each the other service's URL, without a trailing slash. A Blueprint cannot pass one service's URL to another, so they are typed by hand. `VITE_API_BASE_URL` is bundled into the public site, which is fine for a URL and never for a secret. `PASSKEY_RP_ID` is the site's host alone, the origin of `CORS_ALLOWED_ORIGINS` without `https://`: every passkey belongs to it, and a passkey made for one host works on no other ([ADR-0030](adr/0030-passkey-sign-in.md)).
3. **Apply.** Render creates both services and deploys them.
   - `loot-explorer-api` builds the image, runs the pre-deploy command, and starts. It takes traffic once `/api/health` answers. The first ingestion embeds the library for under $0.001.
   - `loot-explorer` runs `npm ci --include=dev && npm run build` in `frontend/` on Node 24, and publishes `frontend/dist`. Every path that is not a file serves `index.html`. Every response carries the headers of `render.yaml`, the Content Security Policy among them.
4. **The URLs.** Each service's page shows its URL. If a name was taken, Render adds a suffix to it. Then correct the three values: `CORS_ALLOWED_ORIGINS` and `PASSKEY_RP_ID` on `loot-explorer-api` and `VITE_API_BASE_URL` on `loot-explorer`, under each service's Environment. Deploy both again. The site must be rebuilt, because the URL is bundled into it.
   - The backend's URL is in `render.yaml` too, in the `connect-src` of the site's Content Security Policy. Correct it there as well, and push it to `main` before the site's new deploy: the push syncs the Blueprint, which gives the site the new header. The [policy check](#checks) shows whether it did. Until then, the browser blocks every request to the backend, the start screen says it can't reach the Minifull server, and the browser's console names `connect-src`.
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

   While the Data API is off, the answer is `503` with `PGRST002`.
4. **The site's policy.**

   ```bash
   curl -sI https://loot-explorer.onrender.com/ | grep -i content-security-policy
   ```

   It prints the policy of `render.yaml`, whose `connect-src` names the backend's URL.
5. **The site.** Open `https://loot-explorer.onrender.com` and choose **Create a new catalog**, then **Create with a passkey** on the step *Your new catalog*. The step asks for the sign-up password: enter the one from the Environment of `loot-explorer-api`. The device asks for its unlock, possibly twice, and the catalog opens with no token. From here on, the browser's console shows no Content Security Policy violation. It does show one failed request, the `403` of the first try for the options, which carried no password: that refusal is what makes the step ask for one. A device without the PRF extension says that its passkeys can't open a catalog: **Create with a token instead** then shows the new token once.
6. **A photo.** Press **+** and pick `backend/evals/recognition/images/demo-clothing-01.jpg` from the repository. The recognition takes about half a minute and costs about 2.6 cents. Save two items. In Supabase, under Storage, the bucket `loot` now holds one folder, named by the account's ID, with one object per saved item. Ask the assistant **"What is in my catalog?"** and open an item from its card: its photo comes from the bucket, through the backend. Then list the bucket with the publishable key of check 3, which must see nothing:

   ```bash
   curl -sS -X POST 'https://<project ref>.supabase.co/storage/v1/object/list/loot' -H 'apikey: <publishable key>' -H 'Content-Type: application/json' -d '{"prefix":""}'
   ```

   It prints `[]`, although the bucket holds the photos.
7. **The knowledge base.** Ask the assistant **"How do I wash my wool sweater?"** The answer has a **Source** line from the library, which shows that the ingestion ran.
8. **The keys.** In Settings, under *Account*, choose **Make a backup token**; the device asks for the passkey's confirmation first, then the token shows once. Under *Passkeys*, the catalog's passkey shows in the list. Choose **Sign out**, then **Sign in with a passkey** on the start screen: the catalog opens without the token, and **I have a token** with the backup token opens it too.
9. **Deletion.** In Settings, delete the catalog. The start screen comes back, and the folder is gone from the bucket.
10. **The logs.** Open the Logs of `loot-explorer-api`. Each request has one JSON line, with no token, no account ID, no photo and no sign-up password ([backend README](../backend/README.md#logs)). Render's own health checks fill the log with `GET /api/health` lines, so search it: `invalid_signup_password` finds the refusals of steps 2 and 6, and `loot_` finds nothing.

## A seed catalog in the cloud

Optional, for a demonstration with the 66 synthetic items of `backend/seed/` and the notes about their owner. Open the **Shell** of `loot-explorer-api`, which a paid instance has, and run:

```bash
python -m app.seed
```

It creates an account, uploads the 8 seed photos to the bucket, embeds the items for about $0.0002, and prints the account's token. The catalog is sealed by the account's key, which only that token opens, so keep the token for as long as the catalog matters: nothing reads it back. It needs no sign-up password, because it creates the account through the service functions rather than the API. Choose **I have a token** on the start screen and paste it. Each run creates another account, and deleting the catalog in Settings removes it.

## Operations

- **Deploys are manual,** because `autoDeployTrigger` is `off` for both services. After a push to `main`, choose **Manual Deploy**, then **Deploy latest commit**, in the page of each service that the push changed: `loot-explorer-api` for `backend/`, and `loot-explorer` for `frontend/`. When both changed, deploy `loot-explorer-api` first, because the new site may call what only the new backend has.
  - A push that changes `render.yaml` syncs the Blueprint, which can deploy the services whose settings changed, at that commit. So push such a change when `main` is ready to go live, and look at the services' Events before deploying them again.
- **The passkeys' domain:** `PASSKEY_RP_ID` binds every passkey of the cloud to `loot-explorer.onrender.com`, which `render.yaml` marks `sync: false`, so a Blueprint made before it asks for nothing: enter it under the Environment of `loot-explorer-api` before the deploy that brings passkeys, or the default, `localhost`, makes the browser refuse every passkey. A move to another domain, a renamed site or a custom one, orphans every passkey, and a catalog without a token is lost with them ([ADR-0031](adr/0031-passkeys-first.md)): before changing `PASSKEY_RP_ID`, make a backup token on the author's account, with **Make a backup token** in Settings, and warn every other account to do the same; then change `PASSKEY_RP_ID` with `CORS_ALLOWED_ORIGINS`, and each account signs in with its token and adds its passkeys again ([ADR-0030](adr/0030-passkey-sign-in.md)).
- **Settings:** each service's Environment holds its variables. A change needs a deploy, and a change to `VITE_API_BASE_URL` a rebuild of the site and the same origin in the policy's `connect-src` in `render.yaml`. The cloud sets no `LANGSMITH_*` variable, so it traces nothing ([ADR-0015](adr/0015-langsmith-tracing.md)).
- **Logs:** each service's Logs. The backend's lines are the JSON lines that the [backend README](../backend/README.md#logs) describes, with the request ID of the `X-Request-ID` header. A `photo deletions` warning that comes back at every run, every five minutes, means that the store refuses the deletions, and the queued photos wait until it accepts them ([Photo deletions](architecture.md#photo-deletions)).
- **Memory:** in the local check, the container ran in about 115 MB at rest, before any model call. If the service's metrics near 512 MB, set `plan: 1c-2g` in `render.yaml` and push.
- **Rotating a secret.** Deploy `loot-explorer-api` after each change.
  - **OpenRouter key:** create a new key, set `OPENROUTER_API_KEY`, deploy, then delete the old key at OpenRouter.
  - **Supabase secret key:** create a new secret key, set `SUPABASE_SECRET_KEY`, deploy, then delete the old key under Settings, API Keys.
  - **Database password:** reset it in Supabase's database settings, set `POSTGRES_PASSWORD`, and deploy. Until the deploy, new connections fail.
  - **Sign-up password:** set a new `SIGNUP_PASSWORD`, such as one from `openssl rand -base64 24`, and deploy. From then on, only the new one creates accounts. Every account made with the old one keeps working, because the password opens only sign-up.
  - **An account token** is replaced by the person who holds the catalog, with **New token** in Settings, or made with **Make a backup token** on a catalog created with a passkey: the token seals the same account key, so no data changes, the old one stops at once, and the passkeys and the sign-ins stay ([ADR-0030](adr/0030-passkey-sign-in.md), [ADR-0031](adr/0031-passkeys-first.md)). The operator cannot replace one, because only the account's credentials open its key.
- **The Free plan pauses a project** after a week without database activity. The health check never queries the database, so Render's checks do not keep the project awake. The periodic job of the photo deletions reads the queue every five minutes, and whether Supabase counts that as activity has not been checked. While it is paused, every request that needs the database fails, until the author restores the project in Supabase's dashboard. The Pro plan never pauses.
- **The pooler bounds the connections** to about 15 on the smallest compute. The backend's pool opens at most 15, and a deploy's pre-deploy command a few more for a moment. A second backend instance would need a larger compute.

### Recreating the database

The migrations start from one that creates the whole schema, so a database that an older migration made, whose revision Alembic no longer knows, is recreated rather than migrated, and its accounts are lost: there are no data migrations ([backlog.md](backlog.md#data-that-no-longer-fits-the-model)). Take a [backup](#backups) first if the data matters.

1. **The tables.** In the SQL editor, drop every table of `public`, Alembic's included. The `vector` extension stays:

   ```sql
   do $$
   declare t text;
   begin
     for t in select tablename from pg_tables where schemaname = 'public' loop
       execute format('drop table %I cascade', t);
     end loop;
   end $$;
   ```

2. **The photos.** Under Storage, empty the bucket `loot`. The queue of photo deletions went with the tables, so nothing else removes the old accounts' folders. Then check the bucket's settings against [its step](#supabase): a size limit of 9 MB and the one type `application/octet-stream`, which the sealed photos need.
3. **The deploy.** Deploy `loot-explorer-api`. Its pre-deploy command creates the schema and ingests the knowledge base, for under $0.001.
4. **A seed catalog,** if wanted, as [above](#a-seed-catalog-in-the-cloud).

A backup or a dump of the old schema holds its data unsealed. Supabase's own expire with their plan's retention, and a dump of the operator's is theirs to delete once it is no longer needed.

### What psql shows

The account's content is sealed by a key that only its credentials open, its token or its passkeys ([ADR-0028](adr/0028-encryption-at-rest.md), [ADR-0030](adr/0030-passkey-sign-in.md)), so `psql`, the SQL editor and the table editor show it as `bytea`, a version byte, a nonce and the ciphertext:

- **Sealed:** `items.payload`, `thumbnail`, `embedding` and `function_embeddings`; `notes.text`; `trials.substitutes`; `decluttering_sessions.target` and `messages`; `before_you_buy_sessions.thing`, `thumbnail` and `messages`; `assistant_messages.text` and `answer`; `accounts.wrapped_key`, the account's key sealed by its token's; and `passkeys.wrapped_key` and `sign_ins.wrapped_key`, the same key sealed by each passkey's and each sign-in's.
- **Readable:** the IDs, the numbers and the times, the links between rows, the statuses and the outcomes, the days of the trials, the photos' names and types, `items.embedding_model`, the notes' sources and positions, `usage_records`, `photo_deletions` and `knowledge_chunks`; the passkeys' credential IDs, public keys, sign counts, labels and times, the hashes and times of the sign-ins, and `passkey_challenges`.
- **The bucket** shows every object as `application/octet-stream`, which no preview opens.

Looking into an account's items takes a passkey or its token, in the app. Nothing on the server, the operator included, reads a catalog without them, and a lost token loses its catalog for good, unless the account has a passkey, as lost passkeys do unless it has a token.

### Embedding an account again

The backfill embeds the items of one account whose embedding is missing or stale, and their functions without a current vector: after a background embedding failed, or after a change of `EMBEDDING_MODEL` or of the template. The vectors are sealed, so it needs the account's token and reaches no other account. An account whose token the operator does not have gets its new vectors through its own saves. Open the **Shell** of `loot-explorer-api` and run:

```bash
python -m app.search.backfill
```

It asks for the token at a prompt that does not echo it, and never takes it as an argument, so it stays out of the shell's history. `--all` embeds every item of the account again, which a change of the template needs. It spends credits, a fraction of a cent for a catalog of hundreds, and prints counts, tokens and cost, never the token or the account's ID.

### Backups

The Free plan takes no backups, and the Pro plan keeps daily database backups for 7 days. Either way, a backup of the database is a dump through the session pooler. The dump holds every account, sealed as the database holds it: restoring it needs no key, and reading an account's content needs its token. Restoring it brings each account back, an account deleted after the dump included, with a token that works again and opens it ([architecture.md](architecture.md#accounts-and-backups)). Keep it outside the repository all the same, because the open columns, such as the counts and the times, are readable.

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
