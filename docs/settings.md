# Settings

The settings of an instance of Loot Explorer, each with its default, an example and what it changes. One is required; every other one has a default that suits a start. [install.md](install.md) puts them to use, and the root [.env.example](../.env.example) lists them in the same words.

- **Where they live:** in `.env` beside `compose.yaml`, one `NAME=value` per line, or in the host's environment variables on a host in the cloud. A missing line, or an empty value, takes the default.
- **When they apply:** at the next start. After a change to `.env`, `docker compose up -d` starts a new container with it; `docker compose restart` keeps the settings that the container started with.
- **How the start checks them:** it names every problem in the log by the setting's name, never by its value, such as `OPENROUTER_API_KEY is not set`, then says "The server did not start: a setting is missing or wrong." and stops ([running.md](running.md#first-errors)). A start that went well logs the settings in effect, without a secret: the data directory, the address, the frontend's directory, the port, the source's address, the five models, the background blur's model, and whether a sign-up password is set and tracing is on.
- **Three are secrets:** `OPENROUTER_API_KEY`, `SIGNUP_PASSWORD` and `LANGSMITH_API_KEY`. Keep `.env` to yourself and out of any repository.

## Required

**`OPENROUTER_API_KEY`** · no default · example: `OPENROUTER_API_KEY=` followed by the key that you make on [openrouter.ai](https://openrouter.ai/)

The key that every model of the app runs on, at the cost of whoever runs the instance: the recognition, the two chats with the assistant's comparison of things that could replace each other, the search, the functions of things and the dictation. The start stops without it, with `OPENROUTER_API_KEY is not set`. A key that OpenRouter refuses, or one without credit, lets the server start, and every request that calls a model then fails ([running.md](running.md#openrouter-refuses)). A credit limit on the key at OpenRouter, with a daily, weekly or monthly reset, caps what the instance spends ([install.md](install.md#what-you-need)).

## The address and sign-up

**`BASE_URL`** · default `http://localhost:8000` · example: `BASE_URL=https://loot.example.com`

The address that people open: `https` with a domain name, or `http` on `localhost`, and a port when it is not the scheme's own, with no path. Passkeys, the only way into a catalog, belong to its host: a browser makes and offers them on that address alone, and only on `localhost` or over HTTPS. Set it when you put HTTPS in front of the app or open it under another name, before the catalogs are created ([install.md](install.md#other-devices-and-https)). After a change, the passkeys made under the old host stop working, and each device comes in again with a recovery code ([running.md](running.md#a-lost-passkey)). Its scheme decides the sign-in's cookie: with `https` the cookie is `Secure`, so a browser keeps a sign-in over HTTPS alone and the plain `http` address of the same machine signs in no more. The API answers only under its host, `localhost`, a name under `.localhost` or an IP address, so that a page that rebinds its DNS to the instance reaches nothing; a proxy in front passes the browser's Host, or the address that it proxies to ([running.md](running.md#the-host-header-names-no-address-of-this-instance)). With `https`, every response also asks the browser to come back over HTTPS alone for a year (HSTS). The pages and the health check answer under any address. The start stops on an address with a path, without `http` or `https`, or with a host that is not a domain name, with `BASE_URL must be the address that people open, such as https://loot.example.com` and what is wrong. It stops as well where no browser would make a passkey: on an IP address, `…, with a domain name: an IP address has no passkeys`, and on plain `http` with a host other than `localhost`, `…, with https: plain http has passkeys on localhost alone`.

**`SIGNUP_PASSWORD`** · no default · example: `SIGNUP_PASSWORD=` followed by what `openssl rand -hex 16` prints

Who may create a catalog. Unset, the instance takes its first catalog from whoever reaches it, and no other: after the first, *Create a new catalog* says that the server creates no more. Set, every creation needs it, the first one's too, in the field *Sign-up password*, which the form shows once *Create catalog* is pressed, and anyone who has it can create a catalog that spends the key's credit. It has 16 to 128 characters and no space at either end, and it is long because nothing limits the guesses at it. Unset, deleting the only catalog opens the sign-up again to whoever reaches the instance first. Removing it closes the sign-up again once the instance has a catalog ([install.md](install.md#the-first-catalog)).

**`PORT`** · default `8000` · example: `PORT=10000`, which a host sets

The port that the server listens on inside the container. Render sets it itself, and the image follows; on Railway, set `PORT=8000` and give the domain that port ([install.md](install.md#railway)). Under Compose, leave it unset: `compose.yaml` maps port 8000 of the machine itself to the container's 8000, and another `PORT` leaves that mapping on nothing. To open the app on another port of your machine, change the port before the container's in the `ports:` line of `compose.yaml` instead, such as `"127.0.0.1:8080:8000"`, and `BASE_URL` with it.

## Models

Each is the ID of a model on OpenRouter, and each purpose has one. Nothing lists the models that the app accepts, so a wrong ID lets the server start and fails at the first request that uses it. The defaults are the models that the app was built and checked with ([architecture.md](architecture.md#models)); another one is your trial.

**`RECOGNITION_MODEL`** · default `google/gemini-3.5-flash-lite` · example: `RECOGNITION_MODEL=google/gemini-3.5-flash-lite`

The model that lists the things in a photo, for the capture and for Before you buy. It must read images and answer to a strict JSON schema.

**`CHAT_MODEL`** · default `openai/gpt-5.6-luna` · example: `CHAT_MODEL=openai/gpt-5.6-luna`

The model of the two chats, the assistant and Before you buy, in their quick mode, which a person chooses under *Answers* in Settings, and in every mode of the comparison of pairs of things in the search for things that could replace each other and of the refresh of the functions. It must call tools and answer to a strict JSON schema. The prompts and the reasoning efforts that the app sends are kept by model. This release holds them for the default and for `openai/gpt-6.1-terra`, which runs on the default's text but in the comparison of pairs, where it has its own. Another model gets the default's prompts at its own default reasoning effort, because an effort of the default's may be one that it lacks: a model whose reasoning cannot be turned off refuses the assistant's `none`. Its own default may be higher, so the chats may be slower and cost more. Nothing has tried such a model yet.

**`THOROUGH_CHAT_MODEL`** · default `openai/gpt-6.1-terra` · example: `THOROUGH_CHAT_MODEL=openai/gpt-6.1-terra`

The model of the two chats in their thorough mode, which a new catalog starts in, until the person chooses *Quick* under *Answers* in Settings, each catalog for itself ([ADR-0038](adr/0038-quick-and-thorough-chats.md)). In the trials of this release it called the same tools as `CHAT_MODEL`, wrote fuller answers, asked which thing was meant where `CHAT_MODEL` changed one it guessed, and cost about five times as much. Another model gets the default's prompts at its own reasoning effort, as under `CHAT_MODEL`. Set it to the same ID as `CHAT_MODEL` to offer no choice: Settings then shows none, and a mode chosen before applies again once the two differ.

**`EMBEDDING_MODEL`** · default `voyageai/voyage-4-lite` · example: `EMBEDDING_MODEL=voyageai/voyage-4-lite`

The model that turns text into the vectors of search, the duplicate check and the search for things that could replace each other. Its vectors must have 1,024 dimensions. After a change, the next start embeds the library of advice and help again, and every thing of the catalogs whose vectors are of the old model, which spends credits.

**`TRANSCRIPTION_MODEL`** · default `openai/gpt-4o-mini-transcribe` · example: `TRANSCRIPTION_MODEL=openai/gpt-4o-mini-transcribe`

The model that turns the chats' dictation into text, through OpenRouter's transcriptions. It must read WebM, Ogg and MP4 audio, which browsers record.

**`OPENROUTER_BASE_URL`** · default `https://openrouter.ai/api/v1` · example: leave it unset

OpenRouter's API. The app speaks OpenRouter's API alone, its model IDs, its transcriptions and the cost that it reports with each answer, so another provider at this address does not work ([backlog](backlog.md#another-provider-or-local-models)).

## The background blur

**`BACKGROUND_BLUR_MODEL`** · default `isnet-768` · example: `BACKGROUND_BLUR_MODEL=off`

The model behind *Blur background*, which a person presses on a thing's photo, in its editor or in the capture review, so that the thing stands out from its neighbours ([ADR-0044](adr/0044-background-blur-by-a-model-in-the-image.md)). It is IS-Net at one of three input sizes, inside the image, on the server's own CPU: no photo leaves the instance for it, and it needs no key and spends no credit. The model loads at the first press, in a process of its own that blurs one photo at a time, and leaves the memory after a minute without work. `off` turns the feature off: no screen shows its buttons, and a photo already blurred stays as it is. What each value needs, measured on Linux with two CPUs:

| Value | The model's peak | A photo | The instance's memory, the app included |
|---|---|---|---|
| `isnet-1024` | about 0.76 GB | about 2.1 s | 1.5 GB |
| `isnet-768` | about 0.57 GB | about 1.1 s | 1 GB |
| `isnet-640` | about 0.48 GB | about 0.8 s, and neighbours stay sharp more often | 1 GB |
| `off` | none | none | 512 MB |

`isnet-768` blurs as well as `isnet-1024` with three quarters of its memory, and smaller inputs take more of the neighbours for the thing. An instance with less memory than its value needs may have the model stopped by the system in the middle of a photo: the app then says that the server ran out of memory while blurring, the server goes on, and the next press starts the model again. The log says each such stop, and one of the whole instance by its host, with what to change, and `/api/health` counts them in `backgroundBlurStops`, after a restart too, so that a value too large for the host shows ([running.md](running.md#the-background-blur)). The start stops on any other value, with `BACKGROUND_BLUR_MODEL Input should be 'isnet-1024', 'isnet-768', 'isnet-640' or 'off'`.

## Limits

**`OPENROUTER_TIMEOUT_SECONDS`** · default `60` · example: `OPENROUTER_TIMEOUT_SECONDS=90`

How long, in seconds, a call to OpenRouter may take for the check of a photo, a recognition, a transcription and the functions of a thing. The chats, the comparisons of the search for things that could replace each other and the embeddings have limits of their own. A call that runs out fails with "unavailable right now" in the app, and OpenRouter may bill it all the same.

**`MAX_UPLOAD_BYTES`** · default `8388608`, 8 MiB · example: `MAX_UPLOAD_BYTES=16777216`

The largest photo that the server takes, and so the largest body of any request but an import. It also bounds each photo inside an archive that *Import* reads.

**`MAX_IMPORT_BYTES`** · default `536870912`, 512 MiB · example: `MAX_IMPORT_BYTES=1073741824`

The largest archive that *Import* in Settings takes, and the most that it may unpack to. A file over it adds nothing, and the alert says that it is too large.

**`MODEL_REQUESTS_PER_MINUTE`** · default `20` · example: `MODEL_REQUESTS_PER_MINUTE=30`

The requests that call a model that one catalog may send in a minute: a recognition, a check of a photo, a message in either chat, the start of a Before you buy session, a dictation, a duplicate check, a refresh of the functions and an import. Past it, the app says "Too many AI requests in a minute. Wait a moment and try again." and the request costs nothing. Saving things does not count. It bounds the pace, not the spending: the key's credit, and a limit set on it at OpenRouter, cap the total.

## Tracing

The three settings of [LangSmith](https://smith.langchain.com), which records the runs of the chats for whoever debugs them ([ADR-0015](adr/0015-langsmith-tracing.md)). Without a key, nothing is traced and nothing is sent.

**`LANGSMITH_API_KEY`** · no default · example: `LANGSMITH_API_KEY=` followed by a key of a LangSmith organization

With it, each run of the assistant and each turn of a Before you buy session goes to LangSmith: the prompt, with the notes about the person and, in a session, the thing and the things of the catalog near it, the conversation, each tool's results, with the names, notes and prices of things, and the answer, though no photo, OpenRouter key, sign-in, account's ID or coordinates. Recognition, the embeddings and the comparisons of pairs in the search for things that could replace each other are not traced; the search's result is, as a tool's result. Leave it unset on an instance that other people use: their conversations would go to your LangSmith account.

**`LANGSMITH_PROJECT`** · default `loot-explorer` · example: `LANGSMITH_PROJECT=loot-explorer-home`

The LangSmith project of the traces, which appears with the first one.

**`LANGSMITH_ENDPOINT`** · default `https://eu.api.smith.langchain.com` · example: `LANGSMITH_ENDPOINT=https://api.smith.langchain.com`

LangSmith's API: the EU region by default, and the US region's at the example's address. A key works only in its organization's region. LangSmith's own variables, such as `LANGSMITH_TRACING`, are not the app's: set none of them, or LangChain traces every run by itself.

## The rest

**`SOURCE_URL`** · default: the app's repository at the tag of the running version, such as `https://github.com/mstrasinskis/loot-explorer/tree/v0.2.0` · example: `SOURCE_URL=https://git.example.com/me/loot-explorer`

Where *Source code*, under *Version* in Settings, leads. Whoever runs a changed version of the app sets it to the source of that version, as the license asks of them ([ADR-0035](adr/0035-releases-and-versions.md)). The start stops on a value that is not an `http` or `https` address with a host.

**`FUNCTION_MATCH_THRESHOLD`** · default `0.75` · example: `FUNCTION_MATCH_THRESHOLD=0.8`

How alike, from 0 to 1, a function of one thing must be to a function of another for the search for things that could replace each other to compare the two things. The chat model then decides about every such pair, so a higher value means fewer pairs: a quicker and cheaper search, which misses more. The default is provisional: no run has calibrated it ([backlog](backlog.md#the-search-for-replaceable-things-not-calibrated)).

## The log

**`LOG_LEVEL`** · default `info` · example: `LOG_LEVEL=warning`

The least level of what the log writes: `debug`, `info`, `warning` or `error`, for the server and the background blur's model alike. `info` writes the start, a line for each request and the model's start and exit; `warning` keeps only the warnings and the errors, such as a photo that could not be deleted or the model stopped for want of memory. The start stops on any other value.

**`LOG_FORMAT`** · default `json` · example: `LOG_FORMAT=plain`

How a line gives its fields: `json`, as one JSON object, `app.main request {"method": "GET", "path": "/api/items", "status": 200}`, or `plain`, as `key=value` pairs, `app.main request method=GET path=/api/items status=200`, which read without a JSON parser. In `plain`, a value with a space, a quote or an equals sign is quoted. The fields, and what the log never holds, are the same in both ([running.md](running.md#logs)).

## Set by the image

The image sets two more, and `.env.example` leaves them out on purpose:

- **`DATA_DIR=/data`,** the data directory, where `compose.yaml` mounts `data/` and a host its volume.
- **`STATIC_DIR=/app/static`,** the built pages of the app, which the server serves beside the API.

Leave both out of `.env`. A line for either replaces the image's value, and so does an empty one: the server then falls back to its own default. For `DATA_DIR` that is a directory inside the container, outside the volume, so the catalogs would vanish with the container; for `STATIC_DIR` it is no pages at all, and a directory that does not exist stops the start. Outside the image, in development, they have the meanings of the [backend's settings](../backend/README.md#configuration).
