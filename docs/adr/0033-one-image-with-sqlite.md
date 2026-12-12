# ADR-0033: One image runs the whole app, with SQLite and the photos in one data directory

**Status:** Accepted · 2026-11-20 · Updated 2026-12-12

[Stage 9](../roadmap.md#stage-9-the-self-hosted-release) builds this ADR step by step. The database, the data directory, the knowledge base's search, the image with its `compose.yaml`, the frontend served by the backend, the start that migrates and ingests, the settings of an instance with `BASE_URL`, the one name, the export and import of a catalog, the image's publishing by the Release workflow ([ADR-0035](0035-releases-and-versions.md)) and the guides of an instance, [install.md](../install.md), [settings.md](../settings.md) and [running.md](../running.md), are built, and the release 0.2.0 published the image. It supersedes [ADR-0007](0007-postgres-pgvector.md) and [ADR-0013](0013-render-and-supabase.md), and revises where the built frontend comes from in [ADR-0001](0001-monorepo-layout.md), the knowledge base's store in [ADR-0005](0005-langchain-for-search-and-the-assistant.md), and who sets the sign-up password and what an instance without one lets in, in [ADR-0014](0014-signup-password.md). [ADR-0034](0034-password-accounts-and-an-instance-key.md) decides the accounts of an instance, [ADR-0039](0039-no-encryption-at-rest.md) that its data is stored in the clear, [ADR-0040](0040-the-sign-in-in-a-cookie.md) that the browser carries a sign-in in a cookie, and [ADR-0035](0035-releases-and-versions.md) its releases. [ADR-0043](0043-accounts-with-passkeys-alone.md) takes the password away: the app then opens over HTTPS or on `localhost` alone, `BASE_URL` takes no other address, and after another host in `BASE_URL` a recovery code signs in where the password did. Stage 10 builds it ([roadmap](../roadmap.md#stage-10-accounts-with-passkeys-alone)), and until then the code implements this ADR.

## Context

- **Who runs the app.** It is to be open source, for people who run it for themselves and a few others, a household at most, on a home server, a NAS, a small rented machine or their own computer. An instance holds a handful of catalogs. Nothing here plans for more, and nobody operates it for strangers.
- **What running it takes today:**
  - **On a machine,** the six steps of [demo.md](../demo.md#setup): uv, Node and Docker installed, the database in a container, the server and the dev server in two terminals. It is a developer's setup.
  - **Staying up,** only Render with Supabase ([ADR-0013](0013-render-and-supabase.md)): two services, a database project and a bucket, configured in two dashboards.
- **What Postgres still does.** The queries over an account's content run in Python, and its vectors are compared in numpy ([ADR-0028](0028-encryption-at-rest.md)). The database stores rows and finds them by their ID and their account. pgvector serves the knowledge base alone: 24 documents with about 150 sections, shared by every account.
- **What in the code is Postgres's own:**
  - the knowledge base's store, `PGVectorStore`, with its `vector` and `tsvector` columns
  - one `JSONB` column, one upsert, one partial index, two identity columns
  - the row locks, `with_for_update`, at seven places
  - row-level security on every table, which exists for Supabase's Data API
  - three migrations, and no SQL written by hand
- **Why Postgres was chosen** ([ADR-0007](0007-postgres-pgvector.md)): a managed Postgres stayed open, and the stack was worth practising. An image that holds everything wants the opposite of the first, and no review of the app expects the second any more.
- **The address is three settings today:** `CORS_ALLOWED_ORIGINS` and `PASSKEY_RP_ID` on the backend, and `VITE_API_BASE_URL` in the frontend's build, because the cloud has two origins.
- **A passkey needs a secure context and a host name:** `localhost`, or a name served over HTTPS. A plain HTTP address on a local network has neither, and an IP address is no relying party.
- **The alternatives weighed:**
  - **Postgres inside the image,** under a process supervisor: the data code stays. So do a second process, the database's memory and its password or socket, and each major version of Postgres becomes an upgrade of the data that the image must carry out unattended.
  - **Two containers under Compose,** the app and the database: two things to run, back up and upgrade, against the aim of one.
  - **A vector database,** sqlite-vec, Chroma, Qdrant or LanceDB: a native extension or a second store, for some 150 vectors. The catalog compares more than that in numpy on every search.
  - **HTTPS inside the image,** with Caddy beside the server: certificates need a public name and open ports, or a DNS provider's key. Many home setups have a proxy or a private network that serves HTTPS already.
  - **The pictures sealed in the browser:** it keeps an operator out of strangers' pictures. Here whoever runs the instance is its owner, or someone its people know.

## Decision

- **One image runs the whole app:** the API, the built frontend, the database and the photos. It is one process, the server with one worker, on one port, over one volume.
- **`compose.yaml` at the root is how the [install guide](../install.md) runs it:** one service, the data directory beside the file, and the settings in `.env`. `docker run` with the same port, volume and `--env-file` does the same.

  ```yaml
  services:
    loot-explorer:
      image: <image>
      restart: unless-stopped
      ports:
        - "127.0.0.1:8000:8000"
      volumes:
        - ./data:/data
      env_file: .env
  ```

- **The database is SQLite,** one file in the data directory, through async SQLAlchemy with aiosqlite, in WAL mode with foreign keys on and a busy timeout. Alembic stays, and one migration replaces the three. Postgres, asyncpg, pgvector, `langchain-postgres`, testcontainers, `backend/compose.yaml` and the row-level security leave.
- **A write takes the database's one write lock.** A transaction that reads what it will then write, where the code locked a row under Postgres, takes that lock as it begins, so that it never reads what another write then changes.
- **The knowledge base needs no vector database.** Its chunks stay in `knowledge_chunks`, each with its vector as bytes. A search compares the question's vector with all of them in numpy, as the catalog's searches do, ranks the full text with SQLite's FTS5 under Porter stemming, and fuses the two rankings by Reciprocal Rank Fusion with the constants of today. `search_by_vector()` keeps its signature, and the ingestion its behaviour: it embeds only the chunks that the table lacks.
- **The backend serves the frontend,** from the directory that `STATIC_DIR` names: a path outside `/api` that is no file gets `index.html`, and these responses carry the Content Security Policy that `render.yaml` sends today, with connections to the site alone. Without the setting it serves none, as in development, so `backend/` still stands on its own ([ADR-0001](0001-monorepo-layout.md)).
- **The image** comes from a `Dockerfile` at the repository's root, in two stages: Node builds `frontend/`, and the backend's image takes the result. It is built for amd64 and arm64, with a health check on `/api/health`. It serves as a user of its own, and starts as root only to give that user the data directory, because some hosts mount a volume as root's.
- **Any host that runs an image with a disk runs it.** The image needs a volume at `/data`, one port, which `PORT` sets where the host sets it, as Render and Railway do, and an HTTPS address in front, which such hosts give. The install guide covers Render, Railway, Fly.io and a rented machine with Docker and Caddy.
- **A start** applies the migrations, makes the knowledge base match the library in the image, and then serves. A failed migration stops it. A failed ingestion does not: the server starts, the log says that the knowledge base is behind, and the next start tries again.
- **One data directory,** `/data` in the image, `DATA_DIR` elsewhere: `loot-explorer.db` and `photos/`. It holds every catalog in the clear, and the disk's encryption and an encrypting backup tool protect it ([ADR-0039](0039-no-encryption-at-rest.md)). A backup is a copy of the directory, which `python -m app.backup` writes into its `backup/` while the app serves: the photos linked, and the database copied from a snapshot that begins under its write lock.
- **The settings:**
  - **One is required,** `OPENROUTER_API_KEY`: the person who runs the instance pays for its models. A start without it stops with a message that names the setting.
  - **Two more matter:** `BASE_URL` and `SIGNUP_PASSWORD`.
  - **The rest keep their names and defaults:** the models, the limits and the tracing.
  - **These leave:** `DATABASE_URL`, `POSTGRES_PASSWORD`, `PHOTO_STORE`, `PHOTO_DIR`, the Supabase settings, `CORS_ALLOWED_ORIGINS`, `PASSKEY_RP_ID` and `VITE_API_BASE_URL`.
  - **`.env.example` at the root** lists every setting with its default and one line on what it does. At each start the log names the settings in effect: the data directory, the address, the models, whether a sign-up password is set and whether tracing is on. It never holds the value of a secret.
- **`BASE_URL` is the address that people open,** `http://localhost:8000` by default. Its origin is the one that may answer a passkey's ceremony, and its host is the relying party. Its scheme decides whether the sign-in's cookie is `Secure` ([ADR-0040](0040-the-sign-in-in-a-cookie.md)). There is one origin, so the CORS setup goes. In development it is the dev server's address.
- **Passkeys work wherever the browser allows them:** on `localhost`, and on a name served over HTTPS. The image speaks plain HTTP, and HTTPS comes from outside it. The install guide gives two ways: a private network that serves the machine under an HTTPS name, such as Tailscale Serve, and Caddy with a domain. On a plain HTTP address the app shows no passkey, and the password signs in ([ADR-0034](0034-password-accounts-and-an-instance-key.md)).
- **OpenRouter stays the only provider, and the app has no mode without its models.** The recognition, the two agents, the judge of the search for replaceable things, the embeddings and the dictation all call it, so a server without the key has nothing to serve.
- **Each person has an account with a catalog of its own,** opened by a name and a password, as [ADR-0034](0034-password-accounts-and-an-instance-key.md) has it. An instance has no administrator and no roles.
- **Sign-up is closed once the instance has a catalog.** An instance without one lets whoever reaches it create the first. After that a creation needs the sign-up password ([ADR-0014](0014-signup-password.md)), which whoever runs the instance sets in `SIGNUP_PASSWORD`. Without the setting nobody creates another catalog: the request gets 403 `signup_closed`, and the start screen says that this instance takes no new catalogs. With the setting, the first catalog needs the password too. The count and the creation are one transaction under the write lock, so no two requests are both the first.
- **A catalog leaves and enters the app as a file.** *Export catalog* in Settings downloads an archive of the items, with their fields, notes, functions and photos, and of the notes about the person, in the clear. *Import* reads such an archive into the open catalog, through the checks of a save, beside its items or, with *Replace catalog*, in place of them. The server builds the archive and reads it, in a request of the catalog's sign-in.
  - **The archive** is a ZIP of `catalog.json`, the items as `PUT /api/items/{id}` takes them, each with its ID, its creation time and its photo's entry, and the notes about the person as `PUT /api/profile` takes them, and of the photos in `photos/`, as they were uploaded. It holds no vector, thumbnail, key, hash or sign-in.
  - **The format has a version of its own,** `1`, apart from the release's. A release refuses a field it does not know, so any change to what the document may hold raises the version, and a release that raises it goes on reading the versions before. An import refuses a version it does not read, with `unsupported_catalog_version` and a message that names it.
  - **An import adds every item as a new one,** under a new ID and the catalog's next number, so a file imported twice adds its items twice. The notes about the person that the catalog lacks join its own, after them. The whole archive is checked before anything is written, within a limit of its own, `MAX_IMPORT_BYTES`, 512 MiB by default, and a refused or failed import adds nothing. The embeddings come after the commit; a failed one keeps the items, as a save's does.
- **One name, Loot Explorer, wherever a name shows:** the page's title, the wordmark, the help and the documents, and the names in the code: the two packages, the sign-in's cookie, `loot_sign_in`, the image, the Compose service and the image's user, `loot-explorer.db`, the prefix of a sign-in's secret, `loot_`, and the client header's value.
- **The image is published** by a GitHub Actions workflow, on a version tag, to GitHub's container registry, as [ADR-0035](0035-releases-and-versions.md) has it. These are two external services of the build, which get the public source and no data. `docker build .` in a clone gives the same image.
- **Render and Supabase leave:** `render.yaml`, `SupabasePhotoStore` and the runbook, `docs/deployment.md`, in whose place the [install guide](../install.md) comes. An instance in a cloud is the same image on a host with a persistent disk.
- **Development and the tests need no Docker.** The backend runs on the host over a file in `backend/data/`, and the tests over temporary files.
- **The commands run in the container,** over the same data directory: the seed, the backfill and the ingestion.
- **A release opens the data directory of the one before,** by the migrations that run at the start. [ADR-0035](0035-releases-and-versions.md) says which releases may ask for more. Until the first published release, a database that exists is recreated, as it has been.

## Consequences

- **Running an instance is one command and one required setting,** and its whole state is one directory.
- **An instance on a public address takes no strangers by default.** Without a sign-up password it holds its first catalog and no more, so nobody else spends its credits or leaves their data on it.
- **Until the first catalog exists, whoever opens the address makes it.** The install guide says to create it right after the first start, or to set `SIGNUP_PASSWORD` before it. An instance whose last catalog is deleted takes a first one again.
- **The tests create many catalogs,** so they run with a sign-up password of their own, which their helper sends. In development, too, every catalog after the first needs the password.
- **A host without a disk cannot run it:** Cloudflare's containers, whose disk is new at each start, and Cloud Run, whose network volumes keep no file locks. Such hosts suit a server without state, with its database elsewhere, which this ADR gives up.
- **A disk binds the instance to one machine.** A host attaches it to one instance, so a deploy stops the old version before the new one starts, and the app is away for that moment.
- **Without OpenRouter the app adds nothing and answers nothing.** Every thing enters the catalog through a photo and the recognition, so while the provider is away or its credits are spent, nothing new enters and no chat answers. Another provider, or models on the instance's own machine, wait until this release is built ([backlog](../backlog.md#another-provider-or-local-models)).
- **No vector database, and none to choose.** aiosqlite joins the dependencies, and four leave with what they pulled in.
- **One writer at a time.** A handful of people never notice it, unless a request holds the write lock while it waits for a model: every other write then waits with it. No route calls a model or an embedding while it holds a transaction, as a reading of every route found, and the tests fail a request that calls out while it holds a connection of the database.
- **SQLite is not Postgres in the details:**
  - **It keeps no time zone,** and SQLAlchemy gives back a naive time from it. The fifteen time columns need a type of their own that returns UTC, or every comparison with an aware time fails.
  - **It alters a table by copying it,** which Alembic's batch mode does.
  - **It locks the database, not a row.**
- **The knowledge base's ranking may shift.** Porter's stemmer is not Postgres's English one, and FTS5 drops no stop words, so the query drops them by a list of its own. The assistant's two smoke checks over the knowledge base ([testing.md](../testing.md)) compare the answers, and they are a paid run. If the full-text side changes none, it can go, as the catalog's did.
- **FTS5 with the Porter tokenizer works** in the project's Python, on SQLite 3.47, and in the image's, on SQLite 3.46.1.
- **A passkey belongs to its host name.** With another host in `BASE_URL`, no passkey signs in until the name returns, and the password signs in meanwhile ([ADR-0034](0034-password-accounts-and-an-instance-key.md)).
- **A copy of the data directory holds every catalog in the clear** ([ADR-0039](0039-no-encryption-at-rest.md)), so a backup needs the care of the data itself, such as an encrypting backup tool.
- **An export is the person's to guard:** it holds a catalog in the clear. It leaves behind the Before you buy sessions, the verdicts of the search for replaceable things, the conversation and the usage.
- **An import spends the instance's credits,** because it embeds its items again, as saves do.
- **An export and an import carry a catalog** from one instance to another, and across a release that cannot migrate it.
- **A plain HTTP address is the app with less:** no passkeys, no dictation and no location for the weather. Where `BASE_URL` is an `https` address, the plain one keeps no sign-in, because the sign-in's cookie is `Secure` ([ADR-0040](0040-the-sign-in-in-a-cookie.md)).
- **No real device has run the passkeys' ceremonies yet** ([backlog](../backlog.md#passkeys-on-real-devices)), and other people's instances bring devices and password managers that the author never sees.
- **A start can migrate the content,** which it reads with no credential of an account. Nothing has done so yet, since a database that no longer fit was recreated ([backlog](../backlog.md#data-that-no-longer-fits-the-model)), and the first published release ends that practice.
- **The app shows Postgres, pgvector and `PGVectorStore` no more.** The agents stay on LangChain.
- **The tests run on the engine that the instances run on,** start faster and need no container.
- **The site and the API are one deploy,** so a release never has one ahead of the other.
- **The gates change hands.** The privacy terms and the spending limits of the [backlog](../backlog.md#gates) were the author's, for a cloud that takes other people's catalogs. On an instance of one's own they are that person's: the README says what leaves an instance, the photos, texts and recordings to OpenRouter and the model providers, and the rounded location to Open-Meteo.
- **Some of the backlog falls away:** the key of the person's own ([BYOK](../backlog.md#user-funded-ai-through-openrouter-byok)), the backups of the cloud's photos and the database's certificate.
- **Publishing the repository needs what this ADR does not decide.** The code is under AGPL-3.0 ([LICENSE](../../LICENSE)), and with it the knowledge base's texts and the pictures ([README](../../README.md#license)). The history holds no secret: it was rewritten without the two that the README once gave its readers ([backlog](../backlog.md#a-history-without-secrets)).
