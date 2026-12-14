# Installing Loot Explorer

Loot Explorer is for personal use: an instance holds your own catalog and those of the people you live with, and is not a service for other people. This guide is for whoever runs an instance of it: on their own computer, on a server at home or on a rented machine. One image runs the whole app, its data lives in one directory, and it needs one setting. [settings.md](settings.md) lists every setting, and [running.md](running.md) covers what comes after the start: upgrades, backups, a lost passkey, the logs and the first errors.

## What you need

- **Docker with Compose:** Docker Desktop on a Mac or on Windows, or Docker Engine with its Compose plugin on Linux ([Docker's install guide](https://docs.docker.com/get-docker/)). The image is built for amd64 and arm64. It has run under Docker Desktop on a Mac; no Linux machine or Windows has run it yet ([testing.md](testing.md#what-nothing-checks)).
- **1 GB of memory for the app,** or 512 MB without the background blur. *Blur background* runs a model inside the image, on the machine's own CPU, which needs about 0.6 GB beside the server's 0.16 GB while it works and leaves the memory a minute after. On a smaller machine or host, set `BACKGROUND_BLUR_MODEL=off`, which hides the button ([settings.md](settings.md#the-background-blur)). Docker Desktop gives its containers more than that by default.
- **An OpenRouter key with a little credit.** Every model of the app runs on [OpenRouter](https://openrouter.ai/), at the cost of whoever runs the instance: the recognition of photos, the two chats with the assistant's comparison of things that could replace each other, the search and the dictation. The first start embeds the app's library of advice and help for under $0.001, a recognition of a photo cost $0.026 in the demonstration, and a question to the assistant under $0.002; the [demo's table](demo.md#what-spends-credits) has the rest. The app limits the pace of the requests, not their sum, so give the instance a key of its own and set a credit limit on the key at OpenRouter, with a daily, weekly or monthly reset: it caps what the instance spends, and once it is spent, every AI feature says that the server's AI credit is used up until the limit resets.

## The quickest way

The app is made for the phone, which photographs the things, so the quickest ways put it on your phones as well as on a computer. Two take the fewest steps:

- **On your own computer, with Tailscale for the phones.** The data stays on your computer, and each phone opens the app over HTTPS wherever it is, while the computer is on and awake. It takes Docker Desktop and four commands.
  1. Install Docker Desktop on the computer, and [Tailscale](https://tailscale.com/download) on it and on each phone, signed in to one Tailscale account. Docker Desktop's setting to start when you sign in brings the app back after a restart.
  2. Follow [Start it](#start-it): the clone, `.env` with your OpenRouter key, and `docker compose up -d`.
  3. Run `tailscale serve --bg 8000`, set `BASE_URL` in `.env` to the `https://…ts.net` address that it prints, and run `docker compose up -d` again ([Tailscale Serve](#tailscale-serve)).
  4. Open that address on the phone and create your catalog, which the phone's unlock makes a passkey for. A device that the passkey does not sync to comes in with a code from *Add a device* in Settings ([The first catalog](#the-first-catalog)).
- **On Railway, in the cloud.** It runs without your computer and needs no command line, for a monthly bill, and whoever controls the Railway account can read the catalogs. [Railway](#railway) has the steps: a service from the image, a volume at `/data`, your key, a sign-up password and `BASE_URL` as its variables, and a domain that Railway makes.

When unsure, start on your computer. A catalog moves to a host later with *Export catalog* and *Replace catalog* in Settings ([running.md](running.md#backup-and-restore)).

## Start it

You need two files from the app's repository, `compose.yaml` and `.env.example`, in a directory of their own:

- **From a clone,** which also holds the source that Compose builds the image from when the registry has none:

  ```bash
  git clone https://github.com/mstrasinskis/loot-explorer.git
  cd loot-explorer
  ```

- **Or the two files alone,** once a release has published the image. They are at the release's tag; take those of the latest release from the [releases](https://github.com/mstrasinskis/loot-explorer/releases), here `v0.4.0`:

  ```bash
  mkdir loot-explorer && cd loot-explorer
  curl -fsSLO https://raw.githubusercontent.com/mstrasinskis/loot-explorer/v0.4.0/compose.yaml
  curl -fsSLO https://raw.githubusercontent.com/mstrasinskis/loot-explorer/v0.4.0/.env.example
  ```

Copy `.env.example` to `.env`, which holds the instance's settings, and keep it to yourself:

```bash
cp .env.example .env
chmod 600 .env
```

Open `.env` in a text editor and fill in the one required setting: `OPENROUTER_API_KEY=`, followed by your OpenRouter key.

Then start it:

```bash
docker compose up -d
```

and open <http://localhost:8000>. The first start creates the database, embeds the library and starts the server; Docker marks the container healthy a few seconds later, which `docker compose ps` shows, and `docker compose logs` shows what the start did. The log's `Uvicorn running on http://0.0.0.0:8000` names every interface inside the container: the address to open is still `http://localhost:8000`.

What `compose.yaml` does:

- **It runs one container,** `loot-explorer`, on port 8000 of the machine itself, restarted unless you stop it, with its settings from `.env` and its data in `data/` beside the file: the database, `loot-explorer.db`, and the photos. It holds every catalog in the clear ([Keep the data safe](#keep-the-data-safe)). The start gives `data/` to the user with the ID 1000, the first user of most Linux systems; where you are another user, copy or delete it with `sudo`.
- **It names the published image,** `ghcr.io/mstrasinskis/loot-explorer` ([its page](https://github.com/mstrasinskis/loot-explorer/pkgs/container/loot-explorer)), with the tag of its version's line, such as `0.4`, and pulls it when the machine has no image of that tag. The release signs where the image comes from, which [GitHub's command line](https://cli.github.com/) checks: `gh attestation verify oci://ghcr.io/mstrasinskis/loot-explorer:0.4 --repo mstrasinskis/loot-explorer` says whether this repository's release workflow built it.
- **It builds the image from the source beside it** when the registry has none of that tag, which takes some minutes the first time. With the two files alone, there is nothing to build from, so they need the published image.
- **It starts the image it has.** `docker compose pull` takes the newer image of the line, and `docker compose up -d` then starts it ([running.md](running.md#upgrading)). `docker compose up -d --build` builds the clone's source in its place.

The line is pinned rather than `latest`, which moves with every release, those that need a step by hand included ([ADR-0035](adr/0035-releases-and-versions.md)).

## The first catalog

Open the address and choose *Create a new catalog*, under *No catalog on this server yet?*. Give it a *Name*, 3 to 40 characters, and press *Create catalog*: the browser asks for the device's unlock, such as Touch ID or the phone's code, and makes the catalog's passkey, which a password manager such as iCloud Keychain or Google Password Manager may sync to the person's other devices. The catalog opens. There is no password and no email. Each person has a catalog of their own, opened by its passkeys, and there is no administrator: whoever runs the instance runs its commands ([running.md](running.md#a-lost-passkey)).

- **Create it at the address you keep.** A passkey belongs to the host of `BASE_URL`, so one made on `localhost` does not sign in at an HTTPS address set later, and each device then comes in with a recovery code ([running.md](running.md#a-lost-passkey)). With HTTPS in front planned, set it up first ([Other devices and HTTPS](#other-devices-and-https)).
- **Another device** signs in with a passkey that syncs to it, or with a code: *Add a device* in Settings, on a device that is signed in, shows one that serves once, for ten minutes, and *Use a code* on the new device's start screen takes it with the catalog's name and makes a passkey of the device.

- **Until the first catalog exists, whoever reaches the address creates it,** and again once the only catalog is deleted. Create yours right after the first start, or set `SIGNUP_PASSWORD` before it on an address that other people can reach.
- **After the first catalog, sign-up closes.** Another try says "This Loot Explorer server already holds its catalog and creates no more. Sign in to it instead."
- **For more people, set `SIGNUP_PASSWORD`** in `.env`, 16 to 128 characters, and run `docker compose up -d`, which starts a new container with the new settings (`docker compose restart` keeps the old ones). *Create a new catalog* then asks for it, the first catalog's too: the field *Sign-up password* appears once *Create catalog* is pressed, because the form learns from the server's answer that it is needed. Give it only to people you trust with the key's credit: anyone with it creates a catalog that spends it.
- **A household shares one catalog by sharing one account,** each person with a passkey of their own, added with *Add a device*, since nothing shares a catalog between accounts ([backlog](backlog.md#a-catalog-shared-by-a-household)).

## Other devices and HTTPS

On the machine itself, `http://localhost:8000` has everything: browsers treat `localhost` as secure, so passkeys, the location for What to wear and the microphone for dictation all work there.

`compose.yaml` publishes the port to the machine alone, so another device reaches nothing at first. A plain address of the machine on a network, such as `http://192.168.1.20:8000`, would sign nobody in anyway: a browser makes passkeys only on `localhost` and over HTTPS, so the start screen there says *Open the secure address* and offers no way in. Another device needs HTTPS in front, either way below, which reaches the app on the machine and needs no change of `compose.yaml`.

HTTPS comes from in front of the image, which speaks plain HTTP. Two ways follow. With either, set `BASE_URL` in `.env` to the HTTPS address, such as `https://loot.example.com`, and run `docker compose up -d`. `BASE_URL` is where passkeys belong: a passkey works only on the host it names, so a passkey made under one address does not work under another, and a device then comes in with a recovery code ([running.md](running.md#a-lost-passkey)). The start refuses a `BASE_URL` under which no browser makes a passkey: an IP address, or plain `http` on a host other than `localhost` ([settings.md](settings.md#the-address-and-sign-up)). An `https` address also makes the sign-in's cookie secure, which a browser keeps over HTTPS alone: from then on each device signs in at the HTTPS address, and the plain one keeps no sign-in. The API answers only under the host of `BASE_URL`, `localhost` and IP addresses, so the proxy in front passes the Host that the browser sent, as both ways below do, or the address that it proxies to ([running.md](running.md#the-host-header-names-no-address-of-this-instance)).

### Tailscale Serve

[Tailscale](https://tailscale.com/) joins your devices in a private network, a tailnet, and [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) gives a machine in it an HTTPS name that only the tailnet reaches. Nothing opens to the internet, and you need no domain.

1. Install Tailscale on the machine that runs the app and on each device that opens it, all signed in to the same tailnet.
2. On the machine, serve the app's port in the background:

   ```bash
   tailscale serve --bg 8000
   ```

   Tailscale asks you to turn on HTTPS for the tailnet if it is off, and prints the address, such as `https://home-server.tailnet-name.ts.net`. `tailscale serve status` shows it again. It keeps serving after a restart of the machine, and `tailscale serve reset` stops it.
3. Set `BASE_URL` to that address in `.env`, and run `docker compose up -d`.

### Caddy with a domain

[Caddy](https://caddyserver.com/) serves the app under your own domain, with a certificate that it gets and renews itself. It needs a domain name whose DNS record points at the machine, and the ports 80 and 443 reachable from the internet; at home, that means forwarding them on the router, and the app is then on the internet for anyone who finds the address.

Caddy can run beside the app under the same Compose. Put this in a file `compose.override.yaml` beside `compose.yaml`, which Compose reads with it, so that `compose.yaml` stays as a release has it:

```yaml
services:
  caddy:
    image: caddy:2
    restart: unless-stopped
    ports:
      - "80:80"
      - "443:443"
      - "443:443/udp"
    volumes:
      - ./caddy:/etc/caddy
      - caddy_data:/data
      - caddy_config:/config

volumes:
  caddy_data:
  caddy_config:
```

and this in `caddy/Caddyfile`, with your domain in place of `loot.example.com`:

```
loot.example.com {
	reverse_proxy loot-explorer:8000
}
```

Set `BASE_URL=https://loot.example.com` in `.env`, and run `docker compose up -d`. The volume `caddy_data` keeps the certificates. With Caddy installed on the machine instead of in a container, the same site block goes into its Caddyfile with `localhost:8000` as the address to proxy to ([Caddy's quick start](https://caddyserver.com/docs/quick-starts/reverse-proxy)).

The app needs a host name of its own, as above: it cannot be served under a path of another site, such as `https://example.com/loot` ([backlog](backlog.md#the-conventions-of-home-servers)).

## A host in the cloud

Any host that runs an image with a persistent disk runs the app, once a release has published the image. Whatever the host, the app needs:

- **The image** `ghcr.io/mstrasinskis/loot-explorer`, at the tag of a line, such as `0.4`. It is public, so a host needs no credential for it, and [its page](https://github.com/mstrasinskis/loot-explorer/pkgs/container/loot-explorer) lists the tags that the releases published. The page's address is not the image's: a host takes the image's.
- **A volume mounted at `/data`,** which keeps the data across deploys. A disk attaches to one instance, so the app runs as exactly one, and each deploy stops the old one before the new one starts: the app is away for that moment.
- **One port,** which the image listens on: 8000, or the value of `PORT`, which some hosts set. The host's HTTPS forwards to it.
- **1 GB of memory,** with the background blur at its default, `isnet-768`, or 512 MB with `BACKGROUND_BLUR_MODEL=off`, and 1.5 GB for `isnet-1024` ([settings.md](settings.md#the-background-blur)). Two CPUs blur a photo in about a second; one takes longer. A host's memory may fall short of its plan's figure: after a few blurs, `https://<your address>/api/health` should show `"backgroundBlurStops": 0`, and any other count says that the model was stopped for want of memory ([running.md](running.md#the-background-blur)).
- **HTTPS in front,** which each host below gives under a name of its own.
- **The settings as the host's environment variables:**
  - `OPENROUTER_API_KEY`, the one that the start requires. A key of its own, with a credit limit at OpenRouter, keeps the host's spending apart and capped.
  - `SIGNUP_PASSWORD`, set before the first start, because the address is public from the first minute: without it, whoever opens the address first creates the first catalog. You enter it when you create yours.
  - `BASE_URL`, the host's HTTPS address, such as `https://loot-explorer-production.up.railway.app`, without a slash at the end. The passkeys belong to its host, and the sign-in's cookie is secure under it. Create the catalogs once it is set: a passkey made under another address does not sign in under it.
  - Not `DATA_DIR` or `STATIC_DIR`: the image sets both, and a variable of either, even an empty one, replaces its value, so that the catalogs would land outside the volume ([settings.md](settings.md#set-by-the-image)). The other settings are optional, and [settings.md](settings.md) lists them.

  Whoever controls the host's account can read every catalog on the volume and in its snapshots.

The steps below follow each host's documentation; nobody has run the app on any of them yet ([testing.md](testing.md#what-nothing-checks)).

### Render

On [Render](https://render.com/docs), create a web service from an existing image:

1. *New*, then *Web Service*, then *Existing Image*, with `ghcr.io/mstrasinskis/loot-explorer:0.4` as the *Image URL* and no *Credential*.
2. Choose a paid instance type: only those can have a disk. With the background blur, the app needs 1 GB, and the instance that has it is the 2 GB one, at $25 a month. On the 512 MB one, at $7, add `BACKGROUND_BLUR_MODEL=off` in the next step, or the system stops the model in the middle of a photo.
3. Add a [disk](https://render.com/docs/disks) with the mount path `/data`.
4. Add the settings as environment variables. Render sets `PORT` itself, and the image listens on it.
5. After the first deploy, set `BASE_URL` to the service's address, which ends in `.onrender.com`, or to a domain of your own.

Render takes a snapshot of the disk every day and keeps it seven days. It does not deploy a newer image of the same tag by itself: *Manual Deploy*, then *Deploy latest reference*, takes it.

### Railway

On [Railway](https://docs.railway.com/), create a service from a *Docker Image*, `ghcr.io/mstrasinskis/loot-explorer:0.4`, then:

1. Attach a [volume](https://docs.railway.com/volumes) to it with the mount path `/data`.
2. Add the settings above as the service's *Variables*, and `PORT=8000`, so that the port the image listens on is the one you give the domain.
3. Under *Settings*, *Networking*, *Public Networking*, choose *Generate Domain*, and give it `8000` as the port the app listens on. The address ends in `.up.railway.app` and has HTTPS; set `BASE_URL` to it.
4. *Deploy*. The deploy's log lists the settings in effect, without a secret, and ends with `Uvicorn running on http://0.0.0.0:8000`.

Railway bills the memory that the service uses, by the second, and the background blur's model holds its share only while it works, so a thousand photos cost a few cents of it. On *Hobby* a service may use up to 48 GB. The *Free Trial* caps a service at 1 GB, which the default fits, and *Free* at 0.5 GB, which needs `BACKGROUND_BLUR_MODEL=off`.

Railway can back up a volume by hand and on a schedule, and its [image auto updates](https://docs.railway.com/deployments/image-auto-updates) can take a newer image of the tag.

On Railway, the account is what guards the catalogs. The volume holds them in the clear ([Keep the data safe](#keep-the-data-safe)), and the account reads it without signing in to the app: [`railway ssh`](https://docs.railway.com/cli/ssh) opens a shell in the container, and [`railway volume files download`](https://docs.railway.com/cli/volume) copies the volume's files. To keep the account to yourself:

- **Turn on [two-factor authentication](https://docs.railway.com/reference/accounts#two-factor-authentication)** on the *Account Security* page, and on whatever signs you in to Railway, a GitHub account, a Google account or a mailbox. Railway then asks for a code from an authenticator app at each sign-in and before a destructive action.
- **Seal the secrets.** Under the service's *Variables*, the three-dot menu of `OPENROUTER_API_KEY`, of `SIGNUP_PASSWORD` and, where it is set, of `LANGSMITH_API_KEY` has *Seal*. A [sealed variable](https://docs.railway.com/guides/variables#sealed-variables) still reaches the app, and no page, API or `railway variables` shows its value again, so keep the value in a password manager first. It cannot be unsealed, and a shell in the container can still read it.
- **Keep only the access that you use.** The *Account Security* page lists the browsers and the command lines that are signed in, and revokes each. The tokens pages of the account's settings and of the project's settings list the API tokens. `railway ssh keys` lists the SSH keys that open a shell, and `railway ssh keys remove` removes one. Whoever else is a member of the project or of its workspace and can deploy reads the volume as you do.
- **Decide about the image auto updates,** under the service's *Settings*, *Source*, *Configure Auto Updates*. With them, a newer image starts by itself, its fixes with it, before anyone has read what it changes: the instance trusts whatever is published under the tag. Without them, it runs the image that you deployed until you deploy again ([running.md](running.md#upgrading)).
- **Keep a copy outside Railway.** Its backups, on the service's *Backups* tab, by hand or *Daily*, *Weekly* and *Monthly*, with no schedule until you choose one, stay under the same account: one restores into the same project and environment alone, and wiping the volume deletes them all. *Export catalog* in Settings saves a person's catalog to their own device, as a file in the clear ([running.md](running.md#backup-and-restore)).

### Fly.io

On [Fly.io](https://docs.fly.io/), with its command line, `fly`, signed in, write a `fly.toml` in an empty directory, with an app name of your own and one of Fly's regions:

```toml
app = "my-loot-explorer"
primary_region = "ams"

[build]
  image = "ghcr.io/mstrasinskis/loot-explorer:0.4"

[env]
  BASE_URL = "https://my-loot-explorer.fly.dev"

[http_service]
  internal_port = 8000
  force_https = true
  auto_stop_machines = "off"
  auto_start_machines = true
  min_machines_running = 1

[[vm]]
  memory = "1gb"
  cpus = 2

[mounts]
  source = "loot_data"
  destination = "/data"
```

Then create the app and its volume, in the same region, set the secrets, and deploy:

```bash
fly apps create my-loot-explorer
fly volumes create loot_data --region ams -s 1
fly secrets set OPENROUTER_API_KEY=... SIGNUP_PASSWORD=...
fly deploy
```

The `[[vm]]` section gives the machine the 1 GB and the two CPUs that the background blur needs; with `BACKGROUND_BLUR_MODEL=off` under `[env]`, `memory = "512mb"` and one CPU do. The secrets on that command line stay in your shell's history, so clear them from it afterwards. A volume lives on one server in one region and attaches to one machine; Fly takes a snapshot of it every day and keeps it five days unless you set another number.

### A rented machine

A small Linux machine from any provider, with 1 GB of memory or 512 MB and the background blur off, runs the app as your own computer does, with Caddy in front:

1. Install Docker Engine with its Compose plugin, then follow [Start it](#start-it) with `SIGNUP_PASSWORD` set before the first start.
2. Point a domain's DNS record at the machine, open the ports 80 and 443 in the provider's firewall, and add Caddy as in [Caddy with a domain](#caddy-with-a-domain).
3. Keep port 8000 to the machine itself, as `compose.yaml` does. Docker opens a published port past a firewall on the machine, such as `ufw`, so `"8000:8000"` there would put the plain port on the internet whatever the firewall says.
4. Copy the backups off the machine, encrypted ([running.md](running.md#backup-and-restore)).

### Hosts that cannot run it

A host whose disk does not persist, or does not lock files, cannot: Cloudflare's containers, whose disk is new at each start, and Google Cloud Run, whose network volumes keep no file locks ([ADR-0033](adr/0033-one-image-with-sqlite.md)). The data directory belongs on a local disk for the same reason: SQLite's locks do not hold on a network share, such as a NAS's folder mounted over the network.

## Keep the data safe

The data directory holds every catalog in the clear: the things with their notes, prices and photos, the notes about each person, the conversations with the assistant and the Before you buy sessions. The app seals none of it, so whoever reads the directory, or a copy of it, reads every catalog on the instance ([ADR-0039](adr/0039-no-encryption-at-rest.md)). Only the passwords and the sign-ins' secrets are kept as hashes.

- **Encrypt the disk** that holds `data/`: FileVault on a Mac, BitLocker on Windows, LUKS on Linux. A disk that is lost, stolen or sold then reads as noise.
- **Encrypt the backups** with a tool that does it, such as [restic](https://restic.net/) or [borg](https://www.borgbackup.org/), under a password of the backup's own that you keep apart from it ([running.md](running.md#backup-and-restore)). A plain copy of `data/`, or of the backup that the app writes into `data/backup/`, in a cloud drive is every catalog in that drive.
- **Keep the machine to yourself.** Whoever has a shell on it, or the account of a host in the cloud, reads the directory without signing in to the app. On a host in the cloud, protect that account, with two-factor authentication first ([Railway](#railway) lists the rest for its own). The volume and its snapshots are as safe as the host keeps them, and the host itself can read them.

## What leaves an instance

The server calls three services, and only for what the app is doing at that moment. Each one is in the code, `backend/app/`, and the [architecture](architecture.md#components) names each service with what it receives.

- **OpenRouter,** at `OPENROUTER_BASE_URL`, with the instance's key, which passes each request to the provider of its model, such as Google, OpenAI or Voyage AI:
  - every photo that is to be recognized, as it was taken, to the recognition
  - the recordings of dictation, which nothing on the instance keeps
  - the messages of the two chats, with the conversation, the notes about you and the text of the catalog that the agents' tools read, such as the names, the notes and the prices of things
  - the text of things, for the refresh of their functions in Settings, and with the notes about you for the comparison of pairs of things in the search for things that could replace each other
  - the text of each thing, as it is saved, and of each search, to be embedded for search, and the library of advice and help at the first start and after an upgrade that changes it
- **Open-Meteo,** only when the assistant answers about the weather: the place named in the question, or the browser's location rounded to two decimals, with no key. It sees the instance's address on the internet, not the person's. Nothing stores or logs the location.
- **LangSmith,** only when `LANGSMITH_API_KEY` is set: the whole runs of the two chats, with their messages, the tools' results and the answers ([settings.md](settings.md#tracing)).

The background blur runs inside the image, so no photo leaves the instance for it. Nothing else leaves it: no telemetry, no check for a newer version, no mail, no analytics. The page loads nothing from another site, since its Content Security Policy lets it run only the site's own scripts and connect to its own origin, and its fonts are in the image. A link that a person clicks, such as *Source code* in Settings or Open-Meteo's credit under a forecast, opens another site only then. What the browser does on its own, such as finding its location or syncing a passkey through a password manager, is the browser's.

Installing it reaches out too: pulling the image asks GitHub's registry for it, and building it fetches the base images and the packages that it is built from.
