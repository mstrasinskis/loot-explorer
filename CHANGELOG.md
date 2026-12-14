# Changelog

What each release changes for the people who run the app and use it. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html) as [ADR-0035](docs/adr/0035-releases-and-versions.md) reads it.

## [Unreleased]

### Changed

- A thing that is never used shows on its card all it has cost as its cost per use, its price and its upkeep so far, in place of $0. Before you buy reckons it the same way.

## [0.7.0] - 2026-12-14

### Changed

- Every thing has a purchase date: the review of a photo has an *Owned* slider under the price and the use, at *Brand New* until you move it, and the editor's *Owned since* no longer offers *Unknown*. The things whose date was unknown count as bought on the day they were added, so their cards show a cost per use, and so does Before you buy. An archive of an earlier release imports its unknown dates the same way.

## [0.6.1] - 2026-12-14

### Fixed

- Adding several photos from an iPhone's library reviewed only the first: the large photos of a library took the page past Safari's memory while the things on them were cut out, and Safari loaded the page anew, which keeps only the photo under review. The things are now cut from each photo with a fraction of that memory, a photo is kept at no more than 4096 pixels a side, and if the page reloads all the same, the review says "Only this photo is left".
- While a photo of several is being looked at, the review no longer offers *Next photo*, which skipped it.

## [0.6.0] - 2026-12-14

### Added

- On a phone, the camera button, *Before you buy* and the photo editor of a thing let you choose a photo from your library as well as take one: an iPhone offers *Photo Library*, *Take Photo* and *Choose Files*.
- Adding from photos takes up to 10 photos at once, from the library or the file picker, and reviews them one after another, *Reviewing photo 2 of 4*, each recognized while the one before is reviewed; the chat then shows every thing kept from all of them.
- *Ask about it* at the foot of a thing's card starts a message to the assistant with the thing's name.
- An answer that read the weather opens with a line of the forecast above the reply, such as *Light rain 9:00–16:00 · 9–12 °C · gusts 6 m/s*, one for each day, up to three.
- `LOG_LEVEL` sets the least level of what the log writes, and `LOG_FORMAT=plain` writes a line's fields as `key=value` pairs in place of a JSON object ([settings.md](docs/settings.md#the-log)).
- `python -m app.auth.delete_account NAME` deletes an account with its catalog, once its name is typed again, for whoever runs the instance ([running.md](docs/running.md#deleting-somebodys-catalog)).

### Changed

- The editor's *Colors* fills the button of each picked color, where a lighter background made it hard to tell from the others.
- *Your things* and *Before you buy* moved from the menu to the top bar, as a backpack and a cart, which carry their names on a wide screen. The menu keeps *Clear chat*, the theme and *Settings*.
- The item's card shows its photo whole, as a square beside the name, where a wide strip cut off its top and bottom. *Blur background* on it is a round button with its icon, filled once the photo is blurred.

## [0.5.0] - 2026-12-14

### Upgrading

- **The instance needs 1 GB of memory, or `BACKGROUND_BLUR_MODEL=off`.** *Blur background* runs a model inside the image, which holds about 0.6 GB beside the server's 0.16 GB while it works and frees it a minute after. On a host or a machine with 512 MB, such as Render's 512 MB instance or Railway's *Free*, set `BACKGROUND_BLUR_MODEL=off`, which hides the buttons; `isnet-1024` needs 1.5 GB ([settings.md](docs/settings.md#the-background-blur)). The image is about 250 MB larger, with the model and its runtime.
- **An archive of this release has version 3,** which an older release refuses. This release still reads the archives of 0.2.0 to 0.4.0.
- **A proxy in front passes the browser's Host.** The API now answers only under the host of `BASE_URL`, `localhost` and IP addresses. Caddy, Tailscale Serve, Railway, Render and Fly.io pass the Host as the browser sent it, and need nothing. A proxy that sends a name of its own, such as nginx proxying to a container by its name, gets *The Host header names no address of this instance.* on every request: have it pass the browser's Host, as nginx does with `proxy_set_header Host $host`.

### Added

- *Blur background* blurs and lightens what lies around a thing on its photo, so that the thing stands out from its neighbours, by a model that runs on the instance itself: no photo leaves the instance for it, and it spends no credit ([ADR-0044](docs/adr/0044-background-blur-by-a-model-in-the-image.md)). It is on the card's photo and in the photo editor, and in the capture review on each kept row's photo, where *Blur backgrounds* blurs every kept row in turn without holding up the rest of the review. *Restore original* puts the photo back as it was, which the instance keeps beside the blurred one, and *Export catalog* carries both. A photo on which the model finds no thing stays as it was, with *Couldn't find the item on the photo.* `BACKGROUND_BLUR_MODEL` chooses the model's input size, `isnet-768` by default, or turns it off.
- The app says "The server ran out of memory while blurring." when the system stops the background blur's model for want of memory, and the log and `/api/health` say when it was stopped, or the whole instance with it, so that a `BACKGROUND_BLUR_MODEL` too large for the host shows: `backgroundBlurStops` counts those stops on the data directory, after a restart too, and `lastBackgroundBlurStop` gives the last with its time and model ([running.md](docs/running.md#the-background-blur)).
- The start embeds, after the library, every thing without a current embedding: one whose embedding failed when it was saved, and every thing after a change of `EMBEDDING_MODEL`, which spends credits. Until then the searches missed such a thing. On most starts nothing is missing and nothing is spent, and a failure is logged while the server starts all the same.

### Changed

- The server compresses its answers for a browser that accepts gzip, the app's files and the catalog among them, which a phone on a slow network loads sooner. The pictures, the export and the chat's streams go as they are.
- A health check that the server answers with 200 writes no line in the log, where Docker's every 30 seconds wrote one each. A failed health check keeps its line.
- When the OpenRouter key's credit, or a limit set on it at OpenRouter, is spent, every AI feature says "The server's AI credit is used up. AI works again once its spending limit resets or its owner adds credit.", where it said that it was unavailable and to try again later. The log line has `out_of_credit`.

### Fixed

- A picked file that is not an image, such as a PDF, now says *Not an image*, where it said that the camera could not provide a photo.
- Two messages sent at once in a Before you buy session are both kept, where the second could replace the first.
- Saving the notes about you while another save of them is under way waits for it, where it could fail.

### Security

- The server stores every photo encoded again, upright and without its metadata: no EXIF, which can hold the camera and the place where it was taken, no XMP and no comment, whether it comes from the app, a script or an imported archive. The thumbnails hold none either. A photo stored before keeps what it had until it is replaced.
- The log line of an answer counts the handles that the model wrote and the app dropped, where it listed them, since they are the model's text. A place for the weather reaches Open-Meteo only as a name, of letters, digits, spaces and the punctuation of names, so that an instruction planted in the catalog cannot send an address, a link or a sentence of it there.
- The API answers only under the host of `BASE_URL`, `localhost` and IP addresses, so that a web page that rebinds its DNS to the instance's address reaches nothing of it, and the health check answers any. The development server answers local names alone. The API's answers ask every cache to keep nothing, and under an `https` `BASE_URL` every response asks the browser to come back over HTTPS alone for a year (HSTS).

## [0.4.0] - 2026-12-13

### Added

- A thing can stand for several identical ones, such as six wine glasses: *Quantity* in the editor, a whole number from 1 to 999, with the price, the upkeep and the use of one of them. The capture review shows each row's quantity in the corner of its photo, ×1 until it changes, a quantity above one stands out, and pressing it opens the editor. *Your things* shows a quantity above one on the photo, and the card shows *Quantity* with *Paid each* and *Upkeep each*. The assistant reads and changes the quantity, counts the things as well as the entries, and sums the catalog's worth and upkeep per thing. Before you buy knows how many of an owned thing there are.
- The recognition counts identical things on a photo, such as six matching wine glasses, as one row with their quantity and the price of one; a pair, such as shoes, counts one. Things that differ, even slightly, stay rows of their own.

### Changed

- *Export catalog* writes version 2 of the archive's format, which holds the quantities. An import still reads version 1, with one of each thing, and the release 0.3.0 and older refuse version 2.

## [0.3.0] - 2026-12-13

### Upgrading

- **The password goes: a catalog opens with a passkey alone.** The start's migration drops the passwords' hashes. A person whose catalog has a passkey signs in with it as before. One without a passkey, or whose passkeys no longer answer, gets a recovery code from whoever runs the instance, `python -m app.auth.recovery_code NAME`, and *Use a code* on the start screen adds a passkey of the device. `python -m app.auth.reset_password` is gone.
- **`BASE_URL` is an HTTPS address, or `localhost`.** Browsers make and use passkeys nowhere else, so the start stops, and says why, on a `BASE_URL` whose host is an IP address, or that is plain `http` with a host other than `localhost`. An instance opened over plain HTTP on a local network needs HTTPS in front ([docs/install.md](docs/install.md)). With the frontend's dev server, `BASE_URL` is `http://localhost:5173`.
- **After a change of `BASE_URL`,** the passkeys of the old address answer no more, and each account needs a recovery code printed after the change ([docs/running.md](docs/running.md)).

### Added

- *Create a new catalog* makes the catalog's first passkey on the device, from the name, and the sign-up password where the server asks for one. When the name was taken meanwhile, the app tells the browser to forget the passkey it just made, where the browser can.
- A one-time code brings in a device that holds no passkey of the catalog. *Add a device* in Settings shows one that lasts ten minutes and signs no device out; whoever runs the instance prints a recovery code with `python -m app.auth.recovery_code NAME`, which lasts an hour and signs every other device out when used. *Use a code* on the start screen takes the name and the code, makes a passkey of the device and opens the catalog. A code serves once, and the database holds only its hash.
- Settings shows whether each passkey syncs or stays on one device, and asks for a second passkey when the only one stays on one device.
- After *Keep N things*, the chat shows under the added things what adding them cost in all, the recognition of each photo and the checks for things already in the catalog, when Settings shows the costs.

### Changed

- A passkey of the catalog, in place of the password, confirms adding a passkey, removing one, *Add a device* and *Delete catalog*. Adding a passkey takes two presses: the confirmation, then the new passkey.
- The catalog's last passkey stays: Settings offers *Remove* on the others only.
- The start screen offers *Sign in with a passkey*, *Use a code* and *Create a new catalog*. On plain HTTP beyond `localhost` it offers no way in, and names the address at which the app opens.
- `python -m app.seed` asks for the catalog's name alone, and prints a recovery code for it.
- The image holds root's `~/.ssh`, which Render's shell and SSH need.

### Removed

- The password, with *Change password* in Settings, the sign-in with a name and a password and its wait after wrong passwords, and *Forgot your password?*.

### Fixed

- A pair of shoes, socks or gloves in a photo comes as one thing to add, not a left one and a right one, also when the two stand apart or turned different ways.
- A photo taken to add things, or for *Before you buy*, opens its page in Safari and in every browser on an iPhone or iPad. After a few photos left without *Keep N things* or *Cancel*, such as by going back, the page loaded anew without the photo, an empty *Adding from a photo*: each photo as taken went into the browser's history, which WebKit allows 64 MB in all. The history now keeps the photo resized, and the page keeps the photo as taken until the next photo. A review or a *Before you buy* photo loaded again cuts its things' photos from the resized photo.
- On an iPhone or iPad, the camera no longer closes now and then with nothing after it: the photo taken for the chat, the catalog page, *Before you buy* or an item came to nothing, and the page stayed as it was. Safari could let go of the camera's request while the camera was open, and the app now holds it until the photo comes back.
- In Settings, the name field of a new passkey suggests the kind of device, such as *iPhone*, where it suggested *This Mac* on every device.
- Safari no longer offers to make up a strong password in the sign-up password field of *Create a new catalog*, which takes the password that the server's owner gave.

## [0.2.0] - 2026-12-10

### Upgrading

- **No data of 0.1.0 is carried over.** Its catalogs stay in its Postgres, which nothing reads any more, and its photos in `backend/data/photos/`, sealed by keys that the new database lacks. With the server stopped, delete `backend/data/`, then, in `backend/`, run `uv run alembic upgrade head`, the knowledge base's ingestion `uv run python -m app.knowledge.ingest`, and, for the demo catalog, the seed, which asks for the catalog's name and password ([backend/README.md](backend/README.md#database)). A data directory made before the accounts with a name and a password is deleted the same way. The Postgres container of 0.1.0 and its volume serve nothing now, and whoever runs them may remove them.

- **A data directory made by a build of `main` with the instance key, `ENCRYPTION_KEY`, does not start.** Its catalogs are sealed under that key, which this version no longer reads, and the migration that stores the content in the clear refuses a database that holds a catalog, and the log says so. Start the build you had, with its key, and have each person save their catalog with *Export catalog* in Settings; then stop it, empty the data directory, start this version, and have each person create their catalog again, with `SIGNUP_PASSWORD` set for more than one, and *Import* the file. The export leaves out the conversation, what the search for replaceable things compared, the Before you buy sessions, the AI use and the passkeys.

- **The data directory holds every catalog in the clear,** and so does each copy of it. Encrypt the disk that holds it, and back it up with a tool that encrypts, such as restic or borg ([docs/install.md](docs/install.md#keep-the-data-safe)).

- **A browser keeps the pictures of 0.1.0 until its site data is cleared.** The app now leaves the items' pictures to the browser's own cache, and no longer reads or deletes the store in which 0.1.0 kept them: signing out leaves it. To remove it, clear the stored data of the app's address in the browser's settings.

- **`BASE_URL` replaces the address's settings.** `CORS_ALLOWED_ORIGINS` and `PASSKEY_RP_ID` in `backend/.env` are read no more. With the frontend's dev server, set `BASE_URL=http://localhost:5173`, or its HTTPS address under `npm run dev-https`, or no passkey is added or signs in there. A passkey belongs to the host of `BASE_URL`, and the password signs in wherever it does not.

### Added

- Accounts with a name and a password. A catalog opens on any device with its name and password, or with a passkey added in Settings. Settings shows the name, changes the password, signs this device or every device out, and deletes the catalog with the password.
- After five wrong passwords in a row for a name, the next try waits a minute, then twice as long after each further wrong one, up to fifteen minutes.
- The server checks at most four sign-ins with a password at once and on two cores at most. Under a flood of sign-ins, the next one is turned away at once, to try again a second later, and counts as no wrong password, while the rest of the app keeps answering.
- Two commands for whoever runs the instance: `python -m app.auth.reset_password NAME` sets a new password for a person who forgot theirs and signs their devices out, and `python -m app.auth.accounts` lists the accounts.
- One image runs the whole app. Beside `compose.yaml`, with the OpenRouter key in `.env`, which the root's `.env.example` lists with every other setting, `docker compose up -d` serves the app at `http://localhost:8000`, to that machine alone until its `ports:` line opens it to the network, with its data in `data/` beside the file. The file names the image as a release publishes it, `ghcr.io/mstrasinskis/loot-explorer`, with the tag of its version's line, such as `0.2`: Compose pulls it when the machine holds none, `docker compose pull` takes the newer one of the line, and `docker compose up -d --build` builds it from the source beside the file, as a start does by itself while no release has published the image.
- Each release publishes the image to GitHub's container registry, `ghcr.io/mstrasinskis/loot-explorer`, for amd64 and arm64, under its version, such as `0.2.0`, its line, `0.2`, and `latest`, once a start of each has answered with that version. Its GitHub release has the changelog's entry as its notes. A candidate, such as `0.2.0-rc.1`, is published under its own tag alone, as a pre-release.
- The image's start, `python -m app.start`, names the settings in effect in the log, without a secret, applies the migrations, makes the knowledge base match the library and serves. It stops on missing or wrong settings, naming each by its name in the same start, and on a failed migration; a failed ingestion leaves the knowledge base behind and the server starts all the same.
- The backend serves the built frontend beside the API when `STATIC_DIR` names it, as in the image, with a strict Content Security Policy on every response.
- `BASE_URL`, the address that people open, `http://localhost:8000` by default, to whose host the passkeys belong, which stops the start when it has a path or a host that is neither a domain name nor an IP address, and `PORT`, the port of the image's start.
- Export and import in Settings. *Export catalog* saves the catalog as a ZIP file, the things with their notes, functions and photos and the notes about you, not encrypted, so it is yours to keep safe. *Import* adds the things of such a file to the open catalog, on this server or another, each as a new one, and the notes about you that it lacks, and *Replace catalog* puts the file's things and notes about you in place of the catalog's, a restore without duplicates, after a confirmation that it cannot be undone; it makes them searchable again, which spends AI credits, and counts as one request against the limit of a minute. A file that is damaged, from a version that this one cannot read, or larger than `MAX_IMPORT_BYTES`, 512 MiB by default, adds nothing.
- `/api/health` answers with the version beside the status, and with the address of its source, `SOURCE_URL`, by default the app's repository at that version's tag. Whoever runs a changed version sets `SOURCE_URL` to its source. The image's start names it among the settings in effect, and stops on a value that is not an http or https address.
- *Version* at the end of Settings names the version that the server runs, to give in a report of a problem, with *Source code*, a link to its source.
- `SECURITY.md`, which says that only the latest release gets fixes and how to report a vulnerability privately, and `CONTRIBUTING.md`, which says how to set up, check and offer a change and how to report a bug.
- The image's labels name its version, the commit it was built from, the address of its source and its license, under the names of the OCI annotations, which `docker inspect` shows. An image built from a clone leaves the first three empty.
- The README says that the knowledge base's texts and the pictures go out under the code's license, AGPL-3.0-only.
- Decluttering in the chat. Ask the assistant to declutter, everything or a part of it, such as your bags: it compares your things pair by pair and shows, under its reply, the groups of things that could replace each other, each thing with what only it does. While it compares, the chat says how far it is and about how long it still takes. The comparisons are kept, so a later search compares only what is new, and a search of a large catalog compares a part and goes on when you ask again. The comparing spends AI credits, which the answer's cost includes.
- The marks *Loved* and *Rethink*, on a thing's card and in the groups of a search. A loved thing is never offered to go, and a thing to rethink is left out of the later searches and waits under *To rethink* in *Your things*, which shows a chip for each mark that some thing has. Only you set a mark: the assistant can list the things you marked, and sets none. An export carries the marks, and an import keeps them.
- Three guides for whoever runs an instance: [docs/install.md](docs/install.md), the start with Compose, HTTPS in front through Tailscale Serve or Caddy, and hosts in the cloud; [docs/settings.md](docs/settings.md), every setting with its default, an example and its effect; and [docs/running.md](docs/running.md), upgrades, backup and restore, a forgotten password, the logs and the first errors. The README starts with the app's screens and the start in a few lines.
- With `CHAT_MODEL=openai/gpt-6.1-terra`, the search for things that could replace each other compares the pairs under a prompt and a reasoning effort of that model's own, which let fewer things go wrongly in its test runs and answer in about half the time. Every other use of the chat model runs on those of the default, `openai/gpt-5.6-luna`.
- *Answers* in Settings, under *AI use*: *Thorough* or *Quick*, which the chat and Before you buy answer with from the next message, on every device of the catalog. Thorough answers are fuller, take longer and cost more, and ask which thing you mean where the quick model may change one it guessed. A new catalog starts in Thorough, and a catalog made before this release in Quick. Whoever runs the instance picks the two models, `CHAT_MODEL` for Quick and the new `THOROUGH_CHAT_MODEL` for Thorough, `openai/gpt-6.1-terra` by default, and the same model in both hides the choice. The search for things that could replace each other and the refresh of the functions stay on `CHAT_MODEL`.
- A backup while the app serves: `docker compose exec loot-explorer python -m app.backup` writes a copy of the data directory into `data/backup/`, in place of the copy there, for a tool such as restic or borg to take on a schedule, and a restore puts that folder in place of `data/`. Saves go on during it, and its photos are hard links, which take no space until the app deletes the originals. Like `data/`, the copy holds every catalog in the clear.
- Each release's image carries the provenance of its build and the list of its packages, an SBOM, which scanners such as Docker Scout read, and a provenance signed through GitHub, which `gh attestation verify oci://ghcr.io/mstrasinskis/loot-explorer:0.2 --repo mstrasinskis/loot-explorer` checks.

### Changed

- The app is called Loot Explorer: in the page's title, the header, the start screen, the messages that name the server, the assistant's greeting, its help and the name that a password manager shows for a new passkey.
- The header shows the tagline whole or not at all: a phone narrower than 390 px shows the name alone.
- Sign-up closes once the instance has a catalog. With `SIGNUP_PASSWORD` set, it stays open to whoever has that password, the first catalog included.
- Passkeys are a quicker way in beside the password, added and removed in Settings with the password, and seal nothing.
- The current password confirms a new password, a passkey's adding and removal and the catalog's deletion, and a new password signs every other device out.
- The seed asks for the new catalog's name and password, and the backfill embeds the items of one account, by its name, or of every account, without an account's credential.
- The database is SQLite: one file, `loot-explorer.db`, beside the photos in one data directory, `backend/data/` unless `DATA_DIR` names another. Neither the app nor its tests need Docker or a database server any more.
- The knowledge base ranks its full text with SQLite's FTS5, under Porter stemming, in place of Postgres's, so an answer from it may cite other advice than before.
- The app calls the API on its own origin, and the backend allows no other: there is no CORS any more.
- `FUNCTION_MATCH_THRESHOLD` is the similarity of two functions from which the search for replaceable things compares their two things, `0.75` by default, where it was the similarity of a replacement's function, `0.8`.
- The repository on GitHub has the app's name, `mstrasinskis/loot-explorer`, as the image has, and a clone's directory is `loot-explorer`.
- An answer of the assistant about the app names a button, a menu item or a screen in plain words, where some answers showed asterisks around the name.
- A turn of a Before you buy session asks its question once, where the session's first turn asked it at the end of the reply and again under it, with any chat model.
- The assistant remembers more of a conversation: it reads the latest 30 exchanges, where it read ten, and once a talk grows longer, the chat model folds the older ones into a summary, which keeps the things that the talk named, so that "that one" still finds the thing an earlier answer meant. Each answer passes on the things it named to the later ones, and the assistant may show and open them again. A fold costs a model call about every ten exchanges of a long talk, which the usage statistics count. After a reload the chat shows the exchanges that the server keeps, 20 to 30 of a long talk, and *Clear chat* deletes the summary with them.
- Before it changes a thing, the assistant checks that the thing is the one you meant, by its name or kind or by what the conversation said of it, and asks when only the thing's notes fit your words, where it sometimes changed such a thing, such as a book whose note says it will be lent to a friend, for "the thing I'm lending to Anna". When your words fit two things alike, such as "the kettle" with two kettles, it changes neither and asks which one you mean, where the quick model changed one of them.
- While the assistant answers, each lookup shows in words, such as "Searched your things for “boots”: 1 item", where it showed the tool call as the model made it; the line *N tool calls* under the answer still lists the calls.
- While the assistant answers, the message field stays open, keeps its focus and takes the next message, which it sends once the answer has come. Before, the field was disabled and lost its focus with every message. The same holds in a Before you buy session.
- The browser's tab names the page, such as "Your things · Loot Explorer", and the open thing by its name.
- The browser keeps the sign-in in a cookie that no script on the page can read, where the page kept its secret in its own storage. The pictures of things load and stay in the browser's cache as ordinary images, which signing out and deleting the catalog clear, and *Export catalog* streams the file to the disk, where the browser held the whole file in memory first. A device signed in before signs in once more. With `BASE_URL` on `https`, a browser keeps the sign-in over HTTPS alone, so open the app at that address. A script reads the sign-in's secret from the `loot_sign_in` cookie of the response that opens it, since no response body holds it, and sends it as the Bearer.
- The assistant cites the knowledge base's advice and help by short codes, such as C1, in place of long IDs, which a model can copy wrong.
- A deleted thing's photo, a replaced photo, the photos of the things that *Replace catalog* replaced and the photos of a deleted catalog leave the disk as soon as the change is saved, and each start of the server deletes, before it serves, what a failure left: the photos that no thing names, the folders of deleted catalogs and the files of a photo's write that stopped halfway. Before, such a photo went through a queue that the server emptied every five minutes, and the new photo of a replacement that failed could stay on the disk for good.
- The log holds one line for each request, the app's JSON line with its request ID. uvicorn's own access line, which repeated it with the client's address, is off.

### Fixed

- A `CHAT_MODEL` or `THOROUGH_CHAT_MODEL` other than the two that the app is tuned for runs at its own default reasoning effort. Before, it got the default model's, the assistant's being none, which a model whose reasoning cannot be turned off, such as Claude, Gemini or Grok, refuses, so every message of the chat failed on it. Such a model may answer more slowly and cost more than the default.
- Deleting a thing, replacing a catalog and deleting an account find the notes and the verdicts that refer to a deleted thing by an index. Before, each deleted thing had the database read both tables whole, of every catalog on the instance, so a large catalog took seconds to go, during which every other save waited or failed. The upgrade's migration adds the indexes.
- A photo is written through to the disk before its thing names it. Before, a power cut just after a save could leave a thing with an empty or missing photo.
- The review of a photo recognizes the photo once. Before, going back to the review after *Keep N things*, or loading its page again, sent the photo to the AI again, a second billed recognition, and showed the things just saved as new ones. Now the review remembers what was found, and after *Keep N things* or *Cancel* going back does not open the review. *Cancel* asks first once a row was changed.
- The editor of a thing asks "Discard changes?" before Escape, a click beside it or the cross in its corner closes it with changes in it. Before, each of them dropped the changes without a word. *Cancel* still drops them at once.
- A message, a save or a page opened while the device has no network fails with "Can't reach the Loot Explorer server." and its *Try again*. Before, the chat stayed on "Thinking…" and a page on its loading state for as long as the network was away, and a server on the same machine could not be reached at all while the browser counted itself offline.
- Leaving the chat while the assistant answers no longer loses the message: the answer joins the chat wherever you are, and the chat opened again shows the message, its lookups and its progress, or its *Try again*. An answer that opens a thing opens it only while you are in the chat, where before it took you there from any page.
- A thing's card opens before its photo has loaded, and a photo that fails to load shows *Try again* in its place. Before, the card waited for the full photo, and a failed photo hid the whole card, with *Edit* and the bin.
- A screen reader reads out each new message and answer of the chat.

### Removed

- The decluttering page with its sessions, and the trials of living without a thing: *Declutter* in the menu, *Declutter these N things* in the chat, the trials above the chat, and the routes under `/api/decluttering`. The search in the chat and the marks take their place. A note that a session saved keeps its label *From decluttering* in *About you*.
- The cloud deployment on Render and Supabase: `render.yaml`, the backend's Dockerfile, the predeploy script and the runbook of the deployment. One image that a person runs on a host of their own takes its place.
- The account token, with its backup in Settings, the creation of a catalog with a passkey alone, and the passkeys' PRF, with the routes `/api/accounts/me/token`, `/api/accounts/with-passkey`, `/api/accounts/with-passkey/options` and `/api/passkeys/confirmations/options`.
- The settings `DATABASE_URL`, `POSTGRES_PASSWORD`, `PHOTO_DIR`, `PHOTO_STORE`, `SUPABASE_URL`, `SUPABASE_SECRET_KEY` and `SUPABASE_STORAGE_BUCKET`, with `backend/compose.yaml`.
- The settings `CORS_ALLOWED_ORIGINS` and `PASSKEY_RP_ID` of the backend, which `BASE_URL` replaces, and `VITE_API_BASE_URL` of the frontend, with `frontend/.env.example`.
- The API's pages at `/docs` and `/redoc` while the backend serves the frontend, since they load scripts that the site's policy refuses. `/openapi.json` stays.
- The encryption at rest of the catalogs: the things, the notes, the conversation, the Before you buy sessions, the verdicts of the search for replaceable things and the photos are stored in the clear in the data directory, under no key of the app, where 0.1.0 sealed them under each account's key. The settings `ENCRYPTION_KEY` and `ENCRYPTION_KEY_PREVIOUS` go with it: a value of either left in `.env` is ignored, and `OPENROUTER_API_KEY` is the one setting that the server requires.
- The privacy check of photos. On an instance of your own you decide what your catalog holds, so a photo now goes to the recognition, and a new photo into a thing's photo editor, without a check for personal data first, and each recognition makes one AI request fewer. The route `POST /api/photos/check`, the error code `personal_data`, *Privacy checks* in Settings' AI use and the setting `PRIVACY_MODEL` go with it; a `PRIVACY_MODEL` left in `.env` is ignored.
- The setting `PERIODIC_JOBS`, which turned off the server's deletion of left photos every five minutes: the start deletes them now. A `PERIODIC_JOBS` left in `.env` is ignored.

## [0.1.0] - 2026-11-20

The first version with a tag: the app before the move to self-hosting ([ADR-0033](docs/adr/0033-one-image-with-sqlite.md)), a React app over a FastAPI server with Postgres, deployed to Render and Supabase. The [README](README.md) says what it does.

### Added

- The license: the code is under [AGPL-3.0-only](LICENSE).

### Removed

- The demo credentials of the author's cloud instance, from the README.
