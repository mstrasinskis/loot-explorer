# Running an instance

What comes after [the install](install.md): upgrades, backups, a forgotten password, the logs and the first errors. The commands run in the directory of `compose.yaml`, on the machine that runs the app. [settings.md](settings.md) lists the settings.

## Upgrading

The app never looks for a newer version, because that would be a request from every instance to GitHub. Watch the repository's [releases](https://github.com/mstrasinskis/loot-explorer/releases) instead: each one's notes are its entry in [CHANGELOG.md](../CHANGELOG.md), and a release that needs a step by hand says so under *Upgrading*. Only the latest release gets fixes, security fixes included ([SECURITY.md](../SECURITY.md)).

**Within a line,** such as `0.2`, which `compose.yaml` pins, a newer image only fixes ([ADR-0035](adr/0035-releases-and-versions.md)):

```bash
docker compose pull
docker compose up -d
```

The first command takes the newest image of the line, and the second starts a new container on it over the same data directory. The start applies the new migrations, which the log shows as `Running upgrade … -> …`, makes the knowledge base match the library of the new image, which spends a little credit when the library changed, and serves.

**To a newer line,** such as from `0.2` to `0.3`:

1. Read the release's notes, its *Upgrading* part first. Before 1.0.0, a new line may need a step by hand, a setting that changed, say.
2. Take a backup, as below. It is the only way back.
3. Put the new line's tag in the `image:` line of `compose.yaml`, such as `ghcr.io/mstrasinskis/loot-explorer:0.3`, or take the new release's `compose.yaml` in place of yours. In a clone, `git checkout v0.3.0` brings both its source and its `compose.yaml`.
4. Run `docker compose pull` and `docker compose up -d`.

An upgrade may skip releases, because the migrations run in order. There is no way down: an older image does not start on a data directory that a newer one migrated, and the way back is the backup taken before the upgrade.

**From the source of a clone,** `docker compose up -d --build` builds the image of the checkout and starts it, as the first start did while no release had published one.

**On a host in the cloud,** a new deploy of the same tag takes the newer image: *Manual Deploy*, then *Deploy latest reference*, on Render, the image auto updates or a redeploy on Railway, and `fly deploy` on Fly.io. A newer line is the tag changed in the service's image, or in `fly.toml`.

## Backup and restore

The data directory, `data/` beside `compose.yaml`, holds everything of every catalog: the database, `loot-explorer.db`, with the files beside it that SQLite writes while it runs, and the photos, in `photos/`. A copy of it is a backup, and it holds every catalog in the clear: whoever has the copy reads them all ([install.md](install.md#keep-the-data-safe)).

**To take a backup,** stop the app for the moment of the copy, so that the database is not written halfway through it:

```bash
docker compose stop
tar -czf loot-explorer-$(date +%F).tar.gz data
docker compose start
```

The start gives `data/` to the user with the ID 1000. On Linux, where your user has another ID, run `tar` with `sudo`. The app is away for the seconds of the copy; a backup while it runs waits in the [backlog](backlog.md#a-backup-while-the-instance-runs).

**Encrypt the copies.** A backup tool that encrypts, such as [restic](https://restic.net/) or [borg](https://www.borgbackup.org/), keeps them closed wherever they go, under a password of the backup's own that you keep apart from them, in a password manager. Give it `data/` between `docker compose stop` and `docker compose start`, in place of `tar`. A plain `tar` archive holds every catalog as it is: keep it on an encrypted disk, and encrypt it before it leaves the machine.

**Keep backups off the machine,** on another disk or another computer, a few of them, the one before each upgrade among them: a backup on the same disk goes with the disk. The data directory itself belongs on a local disk, never a network share, whose file locks SQLite cannot rely on ([install.md](install.md#hosts-that-cannot-run-it)).

**To restore one,** remove the container, put the copy in place of `data/`, and start:

```bash
docker compose down
rm -rf data
tar -xzf loot-explorer-2026-11-21.tar.gz
docker compose up -d
```

with `sudo` before `rm` and `tar` where `data/` is not yours. The instance comes back exactly as the backup was: a catalog created after it is gone, and every device whose sign-in the backup does not hold signs in again.

**A host's snapshots** of its disk, Render's daily ones kept for a week and Fly.io's kept for five days, take the whole disk at one moment, which SQLite reads as it reads a disk after a power cut. Nobody has restored the app from one yet ([testing.md](testing.md#what-nothing-checks)).

**Each person can keep a second line of their own** with *Export catalog* in Settings: a ZIP file of their things with their marks, notes, functions and photos and the notes about them, not encrypted, which *Import* adds to a catalog on this instance or another, and *Replace catalog* puts in place of a catalog's things and notes, a restore without duplicates. It leaves out the conversation with the assistant, what the search for things that could replace each other compared, the Before you buy sessions, the AI use, the passkeys and the account itself ([architecture.md](architecture.md#export-and-import)).

## A forgotten password

There is no administrator and no mail: whoever runs the instance sets a new password for the person, who then changes it in Settings with *Change password*.

```bash
docker compose exec loot-explorer python -m app.auth.reset_password NAME
```

It asks for the new password twice, without showing it, and says `Set a new password for NAME. Every device signs in again.` The catalog stays as it was, and so do its passkeys; every device that was signed in signs in again. A password has 12 to 128 characters, and the command says `A password has 12 to 128 characters.` to a shorter one and `No account has this name.` to a name that no catalog has. The name matches whatever its case.

The names, each with the day its catalog was created:

```bash
docker compose exec loot-explorer python -m app.auth.accounts
```

After five wrong passwords in a row, a name waits before it takes the next one, a minute at first and up to fifteen, the new password too. The server keeps that count in memory: the wait ends by itself, and `docker compose restart` ends it at once.

On a host in the cloud, the same two commands run in a shell of the service, which each host's documentation describes. Nobody has run them there yet.

## Logs

```bash
docker compose logs --tail 100
docker compose logs -f
```

The first shows the last hundred lines, and the second follows the log as it grows, until Ctrl-C. What it holds:

- **The start:** `settings` with the settings in effect, without a secret; the migrations; the ingestion of the library, with its counts and cost; `photo sweep` with how many leftover photos, folders of deleted accounts and temporary files it deleted, when it found any; then `Uvicorn running on http://0.0.0.0:8000`, the port inside the container.
- **A line for each request,** such as `app.main request {"request_id": "4952d4d5…", "method": "GET", "path": "/api/health", "status": 200, "latency_ms": 36}`, after Uvicorn's own line. A failure adds `error_code`, such as `signup_closed` or `provider_error`, and a call to OpenRouter for a photo or a recording adds `upstream_status`, the status that OpenRouter answered. Docker's health check asks `/api/health` every 30 seconds, so a pair of lines comes that often.
- **Warnings and errors** of the start, and of a photo that could not be deleted, which the next start deletes, each by its type.

It never holds a key, a password, a sign-in's secret, an account's ID, a photo, a recording, a location, or what a model wrote or read: the names and notes of things stay out. A failed request's line can be found from the browser: its console logs the failure with the request's ID, the `request_id` of its line.

The log is one level, in that format; a setting for its level waits in the [backlog](backlog.md#the-conventions-of-home-servers).

## First errors

### The server does not start

`docker compose ps` shows the container restarting, or up for a second at a time, and the log says why:

- **A setting is missing or wrong.** The start names each problem by its setting, all of them at once, then says `The server did not start: a setting is missing or wrong.`, such as `OPENROUTER_API_KEY is not set` or `BASE_URL must be the address that people open, such as https://loot.example.com, with no path`. Fix `.env` and run `docker compose up -d` ([settings.md](settings.md)).
- **`The server did not start: the migrations failed.`**: the database could not be brought to the image's version, as when an older image starts on a data directory that a newer one migrated. Start the image you had, or restore the backup taken before the upgrade.
- **`FAILED: This database holds catalogs sealed by an instance key, which this version no longer reads, so nothing changed.`**, before the line above: the data directory was made by a build before the content was stored in the clear, and the migration refuses to change it while it holds a catalog ([ADR-0039](adr/0039-no-encryption-at-rest.md)). Start the build you had, with its `ENCRYPTION_KEY`, and have each person save their catalog with *Export catalog* in Settings. Then stop it, empty `data/`, start this version, and have each person create their catalog again, with `SIGNUP_PASSWORD` set for more than one, and *Import* the file. The export leaves out the conversation with the assistant, what the search for things that could replace each other compared, the Before you buy sessions, the AI use and the passkeys.

### The knowledge base is behind

`The knowledge base is behind the library in the image, because the ingestion failed. The server starts all the same, and the next start tries again.` comes after a line that says why, such as `Embedding failed, so the ingestion stopped:` with OpenRouter's answer. The app works, but the assistant finds only the advice and the help with the app that an earlier start embedded, and none after a first start that failed. Fix the cause, usually the key, then run `docker compose up -d`, or `docker compose restart` when no setting changed.

### OpenRouter refuses

Every feature that calls a model says that it "is unavailable right now", such as "Photo analysis is unavailable right now. Try again later." Its log line has `"error_code": "provider_error"`, or `provider_timeout` for an answer that did not come in time, and the browser's console logs the reason with the request's ID, such as `OpenRouter returned HTTP 402` followed by OpenRouter's words. By its status:

- **401:** the key is wrong or disabled. Check `OPENROUTER_API_KEY` against the keys on OpenRouter.
- **402:** the key's credit, or the limit set on it, is spent. Add credit at OpenRouter.
- **429:** OpenRouter or the model's provider is limiting the requests. Wait, and try again.
- **502:** the model's provider is down, or answered with something that OpenRouter could not read. Try again later.

"Too many AI requests in a minute. Wait a moment and try again." is the app's own limit, `MODEL_REQUESTS_PER_MINUTE`, not OpenRouter's.

### Signing in and creating a catalog

- **"The name or the password isn't right."** The app does not say which. Look the name up with `python -m app.auth.accounts`, and set a new password as [above](#a-forgotten-password).
- **"Too many wrong passwords in a row. Wait a few minutes and try again."** The name waits, up to fifteen minutes, or until a restart.
- **"This Loot Explorer server already holds its catalog and creates no more. Sign in to it instead."** Sign-up closed with the first catalog. Set `SIGNUP_PASSWORD` for more ([install.md](install.md#the-first-catalog)).
- **"This isn't the server's sign-up password. Check it and try again."** The field *Sign-up password*, which appears once *Create catalog* is pressed on a server that has one, asks for the value of `SIGNUP_PASSWORD`, not a password of a catalog.

### Over plain HTTP from another device

`compose.yaml` publishes the port to the machine alone, so this address answers only once its `ports:` line is `"8000:8000"` ([install.md](install.md#other-devices-and-https)). A browser gives passkeys, the location and the microphone only to `localhost` and HTTPS, so on an address such as `http://192.168.1.20:8000`:

- *Add a passkey* gives way to "This browser can't make passkeys.", and *Sign in with a passkey* does not show.
- A weather question gets "This browser cannot share your location here, so the assistant cannot answer this. Open the app over HTTPS and allow location access, or name a place in your question."
- *Dictate* says "This browser can't record audio here. Type your message instead."

HTTPS in front fixes all three ([install.md](install.md#other-devices-and-https)). A passkey made under one address works under that one alone: after a change of `BASE_URL`, sign in with the password and add the passkey again.

Once `BASE_URL` is an `https` address, the plain address keeps no sign-in: the sign-in's cookie is then secure, and a browser keeps it over HTTPS alone, so a sign-in there returns to the start screen at once. Open the HTTPS address ([settings.md](settings.md#the-address-and-sign-up)).

### The page does not open

- **"Can't reach the Loot Explorer server. Check your connection and try again."** The app loaded once, and the server does not answer now: it is stopped or starting again. `docker compose ps` shows its state.
- **Nothing at the address:** the container is not running, or another program holds the machine's port 8000, which Compose names when it cannot start the container. Change the port before the container's in the `ports:` line of `compose.yaml`, such as `"127.0.0.1:8080:8000"`, and `BASE_URL` with it.
- **Nothing at the address from another device,** while the machine itself opens it: `compose.yaml` publishes the port to the machine alone ([install.md](install.md#other-devices-and-https)).
- **A permission error on `data/`** in your shell, on Linux: the directory belongs to the user with the ID 1000. Use `sudo` to copy or remove it.
