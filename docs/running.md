# Running an instance

What comes after [the install](install.md): upgrades, backups, a lost passkey, the logs and the first errors. The commands run in the directory of `compose.yaml`, on the machine that runs the app. [settings.md](settings.md) lists the settings.

## Upgrading

The app never looks for a newer version, because that would be a request from every instance to GitHub. Watch the repository's [releases](https://github.com/mstrasinskis/loot-explorer/releases) instead: each one's notes are its entry in [CHANGELOG.md](../CHANGELOG.md), and a release that needs a step by hand says so under *Upgrading*. Only the latest release gets fixes, security fixes included ([SECURITY.md](../SECURITY.md)).

**Within a line,** such as `0.2`, which `compose.yaml` pins, a newer image only fixes ([ADR-0035](adr/0035-releases-and-versions.md)):

```bash
docker compose pull
docker compose up -d
```

The first command takes the newest image of the line, and the second starts a new container on it over the same data directory. The start applies the new migrations, which the log shows as `Running upgrade … -> …`, makes the knowledge base match the library of the new image, which spends a little credit when the library changed, embeds the things again when the release changed what their vectors are made of, and serves.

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

**To take a backup,** run this while the app serves:

```bash
docker compose exec loot-explorer python -m app.backup
```

It writes a copy of the database and the photos into `data/backup/`, in place of the copy there, and prints where it wrote. The copy is laid out as a data directory, so a restore puts it in place of `data/`. The app keeps serving: the command holds back the database's writes for a few milliseconds, then copies the database as it stood at that moment. It builds the copy in `data/backup.tmp/` and puts it in place at the end, so a tool that reads `data/backup/` never takes half of one, and a failed run leaves the copy before it as it was and says why.

The photos in the copy are hard links to those in `data/photos/`: they take no space until the app deletes the originals, when a thing or its photo is deleted or replaced, and the copy keeps them then. The database is a second file, as large as `loot-explorer.db`. Where a link cannot be made, the command copies the photo.

**Encrypt the copies.** A backup tool that encrypts, such as [restic](https://restic.net/) or [borg](https://www.borgbackup.org/), keeps them closed wherever they go, under a password of the backup's own that you keep apart from them, in a password manager. Give it `data/backup`. A plain archive of it holds every catalog as it is: keep it on an encrypted disk, and encrypt it before it leaves the machine.

**On a schedule,** the command and the tool run one after the other. With cron, in root's crontab, `sudo crontab -e`, for an instance in `/srv/loot-explorer` and a restic repository on another disk, made once with `restic init`:

```
15 3 * * * cd /srv/loot-explorer && docker compose exec -T loot-explorer python -m app.backup && RESTIC_PASSWORD_FILE=/root/.loot-restic restic -r /mnt/backup/loot backup data/backup
```

`-T` runs the command without a terminal, which cron has not. A systemd timer runs the same line. The tool backs up nothing when the command fails, and the command's error goes to cron's mail or the timer's journal.

**Keep backups off the machine,** on another disk or another computer, a few of them, the one before each upgrade among them: a backup on the same disk goes with the disk. The data directory itself belongs on a local disk, never a network share, whose file locks SQLite cannot rely on ([install.md](install.md#hosts-that-cannot-run-it)).

**To restore one,** take the `backup` folder back from the tool, such as with `restic -r /mnt/backup/loot restore latest --target restored`, which puts it under `restored/` at its full path. Then remove the container, put the folder in place of `data/`, and start:

```bash
docker compose down
mv data data.before-restore
mv restored/srv/loot-explorer/data/backup data
docker compose up -d
```

with `sudo` where `data/` is not yours, and remove `data.before-restore` once the app works. The instance comes back exactly as the backup was: a catalog created after it is gone, and every device whose sign-in the backup does not hold signs in again. The start deletes the photos that no thing of the copy names, which saves made while the copy was taken leave.

**With the app stopped,** as when it does not start, a copy of `data/` itself is a backup too, such as `tar -czf loot-explorer-$(date +%F).tar.gz data`, with `sudo` on Linux where your user's ID is not 1000, the one that the start gives `data/` to.

**A host's snapshots** of its disk, Render's daily ones kept for a week and Fly.io's kept for five days, take the whole disk at one moment, which SQLite reads as it reads a disk after a power cut. Nobody has restored the app from one yet ([testing.md](testing.md#what-nothing-checks)).

**Each person can keep a second line of their own** with *Export catalog* in Settings: a ZIP file of their things with their marks, notes, functions and photos and the notes about them, not encrypted, which *Import* adds to a catalog on this instance or another, and *Replace catalog* puts in place of a catalog's things and notes, a restore without duplicates. It leaves out the conversation with the assistant, what the search for things that could replace each other compared, the Before you buy sessions, the AI use, the passkeys and the account itself ([architecture.md](architecture.md#export-and-import)).

## A lost passkey

A catalog opens with a passkey alone, and has no password ([ADR-0043](adr/0043-accounts-with-passkeys-alone.md)). A device that reaches no passkey of it, a new one or one whose passkey is gone, comes in with a one-time code: on the start screen, *Use a code* takes the catalog's name and the code, the device makes a passkey of its own, and the catalog opens. It needs a browser that makes passkeys, over HTTPS or on `localhost`.

**From a device that is signed in,** *Add a device* in Settings, confirmed with a passkey of the catalog, shows the name and a code that serves once, for ten minutes, and signs no device out. A passkey that syncs, through iCloud Keychain, Google Password Manager or another password manager, reaches the person's other devices by itself. Settings marks each passkey *Syncs* or *Stays on one device*, asks for a second passkey when the only one stays on one device, and never removes the last.

**Without one, there is no administrator and no mail:** whoever runs the instance gives the person a recovery code.

```bash
docker compose exec loot-explorer python -m app.auth.recovery_code NAME
```

It prints `A recovery code for NAME, which lives an hour:` and the code, sixteen letters and digits in four groups, such as `7KQ2-M9XD-4TWB-PH3R`, and says `No account has this name.` to a name that no catalog has, whatever its case. Give the code to the person by a way that only they read. Once *Use a code* takes it, every other device signs out, since the lost passkey may be in other hands. A code serves once and lasts an hour, an account has one code at a time, so a new one, from the command or from *Add a device*, replaces the last, and printing one ends no sign-in. The command prints the code once and keeps only its hash, and neither the logs nor the secret scan of [AGENTS.md](../AGENTS.md#secrets) can find it.

The names, each with the day its catalog was created:

```bash
docker compose exec loot-explorer python -m app.auth.accounts
```

### Deleting somebody's catalog

To take somebody's catalog off the instance, delete their account by its name, whatever its case:

```bash
docker compose exec loot-explorer python -m app.auth.delete_account NAME
```

It says how many things the catalog holds and asks for the name, typed again as it shows it; anything else deletes nothing. Then it deletes the account with its things and their photos, its notes, its conversation, its Before you buy sessions and its passkeys, and every device of it signs out at once, while the server runs. It cannot be undone, and a backup taken before still holds the catalog. A person deletes their own catalog in Settings, with *Delete catalog*.

### On a host in the cloud

The same commands run in a shell of the service's container, without `docker compose exec loot-explorer`. Nobody has run them there yet, so a first try may find what the hosts' documentation leaves unsaid, such as a shell without the image's working directory or settings.

- **Railway:** its command line, signed in with `railway login` and linked to the project with `railway link`, registers an SSH key at the first use:

  ```bash
  railway ssh -- python -m app.auth.recovery_code NAME
  ```

- **Render:** the service's *Shell* page in the dashboard, or `render ssh` with its command line, on a paid instance type, which a disk needs anyway. Render asks the image for the running user's `~/.ssh`, which the images after 0.2.0 have.
- **Fly.io:**

  ```bash
  fly ssh console -C "python -m app.auth.recovery_code NAME"
  ```

The shell may open as root: the command runs as the image's user all the same, so the files it writes stay the server's.

## Logs

```bash
docker compose logs --tail 100
docker compose logs -f
```

The first shows the last hundred lines, and the second follows the log as it grows, until Ctrl-C. What it holds:

- **The start:** `settings` with the settings in effect, without a secret; the migrations; the ingestion of the library, with its counts and cost; the backfill, which embeds the things that have no current vector, with its counts and cost, nothing on most starts; `photo sweep` with how many leftover photos, folders of deleted accounts and temporary files it deleted, when it found any; then `Uvicorn running on http://0.0.0.0:8000`, the port inside the container.
- **A line for each request,** such as `app.main request {"request_id": "4952d4d5…", "method": "GET", "path": "/api/items", "status": 200, "latency_ms": 36}`. A failure adds `error_code`, such as `signup_closed` or `provider_error`, and a call to OpenRouter for a photo or a recording adds `upstream_status`, the status that OpenRouter answered. Docker's health check asks `/api/health` every 30 seconds, and a host's may ask more often: one that the server answered with 200 writes no line, and one that failed writes its line as any request does.
- **The background blur's model,** in a process of its own that the first *Blur background* starts: `background blur worker ready {"model": "isnet-768", "load_ms": 51}` as it starts, and `background blur worker exits {"reason": "idle"}` a minute after its last photo, or with `"closed"` when the server stops. The line of each request that blurs adds `blur_ms`, the time that the photo took, its wait for its turn included ([The background blur](#the-background-blur)).
- **Warnings and errors** of the start, and of a photo that could not be deleted, which the next start deletes, each by its type.

It never holds a key, the sign-up password, a sign-in's secret, a one-time code, an account's ID, a photo, a recording, a location, or what a model wrote or read: the names and notes of things stay out. A failed request's line can be found from the browser: its console logs the failure with the request's ID, the `request_id` of its line.

`LOG_LEVEL=warning` keeps only the warnings and the errors, and `LOG_FORMAT=plain` writes the fields as `key=value` pairs, `app.main request method=GET path=/api/items status=200 latency_ms=36`, in place of the JSON object ([settings.md](settings.md#the-log)). Either applies at the next start.

## First errors

### The server does not start

`docker compose ps` shows the container restarting, or up for a second at a time, and the log says why:

- **A setting is missing or wrong.** The start names each problem by its setting, all of them at once, then says `The server did not start: a setting is missing or wrong.`, such as `OPENROUTER_API_KEY is not set` or `BASE_URL must be the address that people open, such as https://loot.example.com, with no path`. Fix `.env` and run `docker compose up -d` ([settings.md](settings.md)).
- **`The server did not start: the migrations failed.`**: the database could not be brought to the image's version, as when an older image starts on a data directory that a newer one migrated. Start the image you had, or restore the backup taken before the upgrade.
- **`FAILED: This database holds catalogs sealed by an instance key, which this version no longer reads, so nothing changed.`**, before the line above: the data directory was made by a build before the content was stored in the clear, and the migration refuses to change it while it holds a catalog ([ADR-0039](adr/0039-no-encryption-at-rest.md)). Start the build you had, with its `ENCRYPTION_KEY`, and have each person save their catalog with *Export catalog* in Settings. Then stop it, empty `data/`, start this version, and have each person create their catalog again, with `SIGNUP_PASSWORD` set for more than one, and *Import* the file. The export leaves out the conversation with the assistant, what the search for things that could replace each other compared, the Before you buy sessions, the AI use and the passkeys.

### The knowledge base is behind

`The knowledge base is behind the library in the image, because the ingestion failed. The server starts all the same, and the next start tries again.` comes after a line that says why, such as `Embedding failed, so the ingestion stopped:` with OpenRouter's answer. The app works, but the assistant finds only the advice and the help with the app that an earlier start embedded, and none after a first start that failed. Fix the cause, usually the key, then run `docker compose up -d`, or `docker compose restart` when no setting changed.

### Things without their embedding

`Some things may have no current embedding, which the searches need to find them, because the backfill failed. The server starts all the same, and the next start tries again.` comes after a line that says why, such as `Embedding failed, so the backfill stopped:` with OpenRouter's answer. The app works, but the assistant's search, the duplicate check and the search for things that could replace each other miss the things that a failed save, a new `EMBEDDING_MODEL` or a new release left without a current vector. Fix the cause, usually the key, then run `docker compose restart`.

### OpenRouter refuses

Every feature that calls a model says "The server's AI credit is used up. AI works again once its spending limit resets or its owner adds credit." when the credit that would pay for the request is spent: OpenRouter answered 402, for the account's balance or the key's limit, or 403 for a budget, the key's own limit among them. Its log line has `"error_code": "out_of_credit"`. Add credit at OpenRouter, raise the key's limit, or wait for its reset, if it has one ([install.md](install.md#what-you-need)).

Any other refusal says that the feature "is unavailable right now", such as "Photo analysis is unavailable right now. Try again later." Its log line has `"error_code": "provider_error"`, or `provider_timeout` for an answer that did not come in time, and the browser's console logs the reason with the request's ID, such as `OpenRouter returned HTTP 401` followed by OpenRouter's words. By its status:

- **401:** the key is wrong or disabled. Check `OPENROUTER_API_KEY` against the keys on OpenRouter.
- **403:** a guardrail or a moderation of OpenRouter's refused the request.
- **429:** OpenRouter or the model's provider is limiting the requests. Wait, and try again.
- **502:** the model's provider is down, or answered with something that OpenRouter could not read. Try again later.

"Too many AI requests in a minute. Wait a moment and try again." is the app's own limit, `MODEL_REQUESTS_PER_MINUTE`, not OpenRouter's.

### The background blur

The model runs one photo at a time, in a process that holds about 0.6 GB at the default while it works and frees it a minute after ([settings.md](settings.md#the-background-blur)). An instance with too little memory for its `BACKGROUND_BLUR_MODEL` stops the model, or is stopped whole by its host, and each such stop is kept in the database, so that it still shows after a restart: the log says it, as below, and `/api/health` counts them in `backgroundBlurStops`, with the last in `lastBackgroundBlurStop`, its time, its model and its `exitStatus`. Give the instance more memory, choose a smaller input, `isnet-640`, or set `off`.

- **"The server ran out of memory while blurring. Its owner can give it more memory or set a smaller blur model."**, with `The background blur's worker was stopped by SIGKILL, which Linux sends when the memory runs out` and a request's line with `"status": 503, "error_code": "out_of_memory"`: the system stopped the model in the middle of a photo, because the instance has less memory than its `BACKGROUND_BLUR_MODEL` needs. The server goes on, the photo stays as it was, and the next press starts the model again. The model is the first process that the system stops when the memory runs out, before the server.
- **"Couldn't blur the background."**, with a request's line with `"status": 500`: the model ended otherwise, which the log says with `The background blur's worker stopped unexpectedly.` and its `exit_status`, or a photo took longer than a minute, after `The background blur took longer than 60 seconds.`, which is no stop: the server stopped the model itself.
- **`The server stopped while the background blur's worker ran`** in the log of a start: the whole instance stopped while the model was loaded, as a host stops an instance that goes beyond its memory, and the line names the model. The host's own log or dashboard tells whether the memory was the reason; the same line again after the next presses says that it was.
- **"Couldn't find the item on the photo."**, with `"status": 422, "error_code": "nothing_found"`: the model found nothing that stands out, as for a thing the colour of its floor. The photo stays as it was.
- **No *Blur background* anywhere:** `BACKGROUND_BLUR_MODEL` is `off`, which the start's `settings` line shows, or the page loaded while the server was away and asks again at its next load.

### Signing in and creating a catalog

- **"This server doesn't know this passkey. Use a code from Settings on a device that's signed in, or from whoever runs this server."** The passkey chosen belongs to no catalog of this server: to one deleted, to a database emptied or restored from before the passkey was made, or to another server under the same host name. A code brings the device in, as [above](#a-lost-passkey).
- **"The name or the code isn't right, or the code has expired. …"** The app does not say which. Look the name up with `python -m app.auth.accounts`. A code serves once, and a newer one replaces it: print a new one, or make one with *Add a device*.
- **"This browser can't use passkeys, which sign you in to Loot Explorer. Try another browser, or another device."** The browser has no WebAuthn, and nothing else opens a catalog.
- **"This Loot Explorer server already holds its catalog and creates no more. Sign in to it instead."** Sign-up closed with the first catalog. Set `SIGNUP_PASSWORD` for more ([install.md](install.md#the-first-catalog)).
- **"This isn't the server's sign-up password. Check it and try again."** The field *Sign-up password*, which appears once *Create catalog* is pressed on a server that has one, asks for the value of `SIGNUP_PASSWORD`, not a password of a catalog.

### The Host header names no address of this instance

Every request to the API answers 400 with *The Host header names no address of this instance.*, which the browser's console shows, and the log has `"status": 400, "error_code": "invalid_request"` for each; the start screen says that the sign-in timed out. The API answers only under the host of `BASE_URL`, `localhost`, a name under `.localhost` and IP addresses, so that a web page that rebinds its DNS to the instance reaches nothing. Either the app is opened under another name than `BASE_URL`'s, such as a second domain of the host, which no passkey of the instance would sign in under anyway, or a proxy in front sends a name of its own, such as nginx proxying to `loot-explorer:8000`: have it pass the browser's Host, with `proxy_set_header Host $host` in nginx. The health check answers under any name, so a host's check stays green meanwhile.

### Over plain HTTP from another device

A browser gives passkeys, the location and the microphone only to `localhost` and HTTPS. On a plain address such as `http://192.168.1.20:8000`, the start screen says *Open the secure address* and offers no way in, and the server does not start with such an address as its `BASE_URL`: `BASE_URL must be the address that people open, such as https://loot.example.com, with a domain name: an IP address has no passkeys`, or `…, with https: plain http has passkeys on localhost alone` for a name. HTTPS in front fixes it ([install.md](install.md#other-devices-and-https)).

A passkey made under one address works under that one alone. After a change of `BASE_URL`, each person brings their devices in again with a recovery code, as [above](#a-lost-passkey), and the passkeys of the old address stay in their password managers until they delete them.

Once `BASE_URL` is an `https` address, the plain address keeps no sign-in: the sign-in's cookie is then secure, and a browser keeps it over HTTPS alone ([settings.md](settings.md#the-address-and-sign-up)).

### The page does not open

- **"Can't reach the Loot Explorer server. Check your connection and try again."** The app loaded once, and the server does not answer now: it is stopped or starting again. `docker compose ps` shows its state.
- **Nothing at the address:** the container is not running, or another program holds the machine's port 8000, which Compose names when it cannot start the container. Change the port before the container's in the `ports:` line of `compose.yaml`, such as `"127.0.0.1:8080:8000"`, and `BASE_URL` with it.
- **Nothing at the address from another device,** while the machine itself opens it: `compose.yaml` publishes the port to the machine alone ([install.md](install.md#other-devices-and-https)).
- **A permission error on `data/`** in your shell, on Linux: the directory belongs to the user with the ID 1000. Use `sudo` to copy or remove it.
