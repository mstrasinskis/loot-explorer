# Simplification review

This review covers the whole repository at `011cfdb4` (2026-12-10), before the first public release. It asks three questions:

1. What falls short of current standards?
2. What is worth improving?
3. Above all, what can be simplified?

Two read-only passes read the backend and the frontend. The documents, the image and the workflows were measured. Claims marked *unverified* were not checked in the code. Line counts are rough, and they include the tests where the text says so.

## Summary

The code is current and disciplined.

- **Toolchains:** Python 3.13 with uv and Ruff, React 19 with TypeScript 6, Vite 8, Tailwind 4 and Biome.
- **Checks:** `tsc -b` and Biome are clean. The 1,451 backend tests pass in about two minutes, and no test reaches the network.

What costs the most is not the code. It is two things:

- **Mechanisms left from the cloud deployment.** Render, Supabase and two origins needed them. The one image does not ([ADR-0033](adr/0033-one-image-with-sqlite.md)).
- **The documents.** They now grow as fast as the code.

## Decided

### The photo privacy check goes

Done: the check is removed, and ADR-0026 with it.

On a self-hosted instance the person decides what their catalog holds, so the guard of ADR-0026 was no longer needed. There were two more reasons:

- It did not keep the photo from a provider. `PRIVACY_MODEL` defaulted to the same model as `RECOGNITION_MODEL`.
- `PUT /api/items/{id}/photo` and the import stored photos unchecked anyway.

Its removal took all of this:

- `backend/app/privacy/` and `POST /api/photos/check`
- the code `personal_data` with its `categories`, and `privacyUsage`
- the usage kind `privacy`, and its part of the usage in Settings
- the check before both recognitions and in the photo editor, with `photoCheckApi.ts` and the texts of `photoPrivacy.ts`
- `PRIVACY_MODEL`
- the privacy eval and its smoke check
- the lines about it in the help, the architecture, the security review, the testing guide and the settings guide

That is about 1,400 backend lines with the tests and the eval, plus the frontend's share. Each recognition now makes one model call fewer and waits one deadline less.

### The agent instructions split into many files

Done: the code map lives in 28 `AGENTS.md` files beside the code, and the 31 files together came down from about 29,100 words to about 17,500.

The three `AGENTS.md` files hold about 28,600 words, about 38,000 tokens, and every session of an agent loads them. One bullet of `backend/AGENTS.md` alone is a paragraph of 1,797 words.

[ADR-0004](adr/0004-agents-md.md) already allows as many `AGENTS.md` files as the code needs. Claude Code loads a nested `CLAUDE.md` only when it reads files in that directory. So the split works like this:

- **The root and the two package files** keep the commands, the rules and the pitfalls.
- **Each part of the code map** moves into an `AGENTS.md` beside the code it describes, each with its shim. Examples: `backend/app/assistant/`, `backend/app/auth/`, `frontend/src/features/capture/`.

A session then loads the part it works in, not all of it.

Splitting alone does not lower the cost of keeping the text true. Each part also gets short sentences, and it stops retelling what the code already says: which function calls which, and every constant.

### The seal of the data at rest goes

Done: the content is stored in the clear, and [ADR-0039](adr/0039-no-encryption-at-rest.md) supersedes [ADR-0028](adr/0028-encryption-at-rest.md) and the instance key of [ADR-0034](adr/0034-password-accounts-and-an-instance-key.md).

The seal protected only a copy of `data/` taken without `.env`, and `compose.yaml` keeps the two side by side. Whoever runs the instance reads every catalog anyway, and the disk's encryption or an encrypting backup tool such as restic or borg protects the same copies. Once a release is public, removing the seal would be a data migration, and the project makes none, so it went before the tag `v0.2.0`.

What it cost:

- 25 backend modules imported `app.crypto`, and a key parameter ran through the catalog, the search and the agents.
- The vectors needed a sealed format, and the start a check of the key and the rewrap under a new one.
- `ENCRYPTION_KEY` was a required setting, and its loss lost every catalog.

That is about 1,250 lines with the tests. The filters of the catalog and the searches still run in Python and numpy, and could move into SQL now. A database with accounts from before is refused by the new migration, and its catalogs come over by the export.

### The sign-in moves into a cookie

Done: the browser carries the sign-in in an `HttpOnly` cookie and caches the pictures itself, and [ADR-0040](adr/0040-the-sign-in-in-a-cookie.md) supersedes [ADR-0029](adr/0029-pictures-on-the-device.md) and revises the sign-in of [ADR-0034](adr/0034-password-accounts-and-an-instance-key.md).

The frontend kept the sign-in's secret in Zustand's persisted store and sent it as `Authorization: Bearer`. An `<img>` cannot send that header, so every picture took a long path: fetch, blob and data URL, kept in TanStack Query and in a Cache Storage layer of the app's own. The export loaded the whole ZIP into memory before saving it. ADR-0029 rejected the HTTP cache because of the cross-origin preflight and the cloud's egress, and both left with the one origin. ADR-0034 rejected a cookie because "the loading of the pictures would change". That change is the gain.

What took its place:

- **The cookie:** `loot_sign_in`, `HttpOnly; SameSite=Lax; Path=/api`, and `Secure` when `BASE_URL` is HTTPS. Bearer stays accepted for scripts, the tests and the smoke checks.
- **The pictures:** `<img loading="lazy" src="/api/items/{id}/thumbnail?v={photoVersion}">`, served `private, max-age=31536000, immutable`.
- **Sign-out and deletion:** they answer with `Clear-Site-Data: "cache"`. Safari's support of this is *unverified*.
- **The export:** a plain `<a href download>`, which streams to the disk.
- **CSRF:** `SameSite=Lax` and the existing `X-Requested-With` requirement, which every route keeps but the two picture routes and the export, GETs that change nothing.

That is about 250 lines of the frontend, and a script on the page can no longer read the 30-day credential. A device signed in before signs in once more. The draft of ADR-0032 in the author's checkout was written for the token model, so it still needs a decision.

### The photo deletion queue and the periodic jobs go

Done: a photo is deleted after the commit that lets go of it, one sweep at the start deletes what a failure left, and [ADR-0041](adr/0041-photos-deleted-after-the-commit.md) supersedes [ADR-0027](adr/0027-periodic-jobs.md).

ADR-0027 was written for photos in Supabase storage. Today the photos are files in the same container, and the queue was the only periodic job left.

- **What took its place:** the file of a deleted item, a replaced photo or an item that a replacing import replaced, and the folder of a deleted account, go after the commit, on a best-effort basis. Before serving, one sweep at start deletes:
  - the files that no `items.photo_file` names
  - the folders of deleted accounts
  - leftover `*.tmp` files
- **Gained:** the sweep also covers the gap that ADR-0027 admitted, a replacement whose commit fails.
- **Size:** `photo_deletions.py`, `periodic.py`, the table `photo_deletions` with a migration, four background tasks, `PERIODIC_JOBS` and most of their tests went. The sweep and its tests took about as many lines, so the count stayed level: what went is a table, a loop of jobs and four background tasks.
- **Lost:** orphan files, photos that no item names, wait on the disk until the next restart.

### Small mechanisms go

Each is its own change.

- **LangChain's `Embeddings` base class:** done. `OpenRouterEmbeddings` is a client of our own, with `embed()` alone, and the four methods of LangChain's interface, which only the tests called, went with the base class.
- **`langchain-text-splitters`:** done. A chunker of our own splits each document at its headings and a section longer than 1,500 characters between its paragraphs, without an overlap. It makes the same 182 chunks of today's library as the splitters, the largest 1,862 characters with its title, section and tags. Its revision went up, so the next ingestion embeds every chunk again, for under $0.001.
- **The test-only code:** done. `search_knowledge()` is gone, and its tests call `search_by_vector()`, as the tools do. `run_assistant()` is a helper of `tests/test_assistant_agent.py`, the one file that called it. The `CatalogContext` base is folded into `ToolContext`, the one context that the code builds, and the `PhotoStore` protocol into its one store, which keeps the name. The tests' failing stores subclass it.

## Simplifications, ranked

### 1. The documents

- **Size:** `architecture.md` holds about 45,000 words. All the Markdown together holds about 260,000 words, against about 27,000 lines of code.
- **Growth:** since 2026-11-01, about 101,000 words of Markdown were added, against about 99,000 words of code and tests.
- **Churn:** 60 of the 139 commits of that period changed an `AGENTS.md`.

The simpler shape:

- Split the agent instructions as decided above.
- Bring `architecture.md` down to a few thousand words around its diagrams.
- `product-direction.md` and `excess-review-proposal.md` are deleted. Both described a design that [ADR-0036](adr/0036-decluttering-in-the-chat.md) replaced, and git keeps them.
- For a public repository, these documents are also the first thing a reader opens.

### 2. Smaller mechanisms

| Mechanism | Simpler | Lines |
|-----------|---------|-------|
| The audio duration parser, `backend/app/transcription/duration.py` (306 lines), which counts WebM, Ogg and MP4 packets | Rely on a lower byte cap (about 1 MiB), the frontend's stop at a minute and the request limit | ~550 with tests |
| The SIGTERM handling of `backend/app/start.py` for PID 1 | `init: true` in `compose.yaml`, or `tini` as the image's entrypoint | ~200 |
| The tunings by model ([ADR-0037](adr/0037-tunings-by-model.md)): five tables hold ten tunings, Luna's and Terra's, and only the judge's differ | A prompt and an effort per use, with one override for the judge's second model | ~100 |
| Four direct model calls: recognition, the extraction of the functions, the judge and the summary | One `chat_json()` helper over `post()`, which returns the JSON and the usage | ~120 |
| `scripts/release.py` (561 lines, 378 of tests), which writes the version into five files | Take the version from the tag at build time, or use release-please | ~600 |
| Test-only code: `search_knowledge()`, `run_assistant()`, the `CatalogContext` base, the one-implementation `PhotoStore` protocol | Done: removed, or moved into `tests/` | ~150 |

The tunings had a trap for whoever runs the app, now closed. A `CHAT_MODEL` without a tuning ran on Luna's reasoning efforts, and OpenRouter's model list showed that 138 of the 327 models that can run the app, Claude, Gemini and Grok among them, cannot turn reasoning off, and refuse the assistant's `none`. Such a model now runs on Luna's prompts at its own default effort, and Terra, which was measured on Luna's tunings, has them as its own.

### 3. Duplication in the frontend

- **The recognition flow:** a photo, one billed recognition, then the result, the refusal or the retry. It is built twice.
  - The capture review keeps about ten `useState`s, refs and the history state by hand (`features/capture/CapturePreview.tsx`).
  - Before you buy uses a query (`features/beforeYouBuy/BeforeYouBuy.tsx`).
  - The camera → resize → navigate step exists three times.
  - One `usePhotoRecognition()` hook and one `useTakePhoto()` save about 100 lines. They also stop Before you buy from recognizing again after a reload.
- **The two chats:** they repeat the user's bubble, the item cards, the sources and the `itemsById` memo. Shared parts save about 50 lines.
- **Errors:** they follow two conventions. Some API functions turn a failure into `new Error(userMessage(...))`, and some pages pass the raw `ApiRequestError` on. One convention would drop the `cause` plumbing.
- **WebAuthn:** `webauthn.ts` (142 lines) can shrink to about 40 with `PublicKeyCredential.parseCreationOptionsFromJSON()` and `toJSON()`, once the app sets a browser floor. The exact Safari version is *unverified*.

### 4. LangChain: not now

LangChain and LangGraph cost a lot:

- about 30 of the 69 runtime packages
- the pin `pydantic<2.13` from the OpenRouter SDK
- three workarounds in `backend/app/llm/chat.py`
- a cancellation queue in `backend/app/assistant/agent.py`
- test doubles tied to their internals

A tool loop of about 200 lines on `post()` could replace them. But the saving in lines is small, the risk lies in the agent's loop, and the stack is worth something to the author.

Two cheap steps were taken, as the Decided section records: the embeddings left LangChain's `Embeddings` base class, and a chunker of our own replaced `langchain-text-splitters`.

## Standards

- **Python type checking:** done. ty checks the backend, its tests included, at its default rules, in CI and in under a second; of the three checkers tried, it gave the fewest false positives on this stack.
- **The built app is never tested in a browser:** done. `npm run test:built` runs one test of the build on the real backend, under its Content Security Policy, with the sign-in's cookie, in Chromium and WebKit, and the Checks workflow runs it.
- **No unit tests in the frontend.** Pure logic is covered only through e2e: the purchase-date math, the cost per use, the catalog view, the note and function drafts, the SSE parsing and `userMessage()`. Vitest suits it.
- **One browser:** done. The specs run in Desktop Chrome and in WebKit as an iPhone 15. Dictation stays Chromium's, whose fake microphone WebKit lacks, the passkeys run on a software authenticator in the page in both, and Firefox runs nothing.
- **Dependency updates:** done. Dependabot opens a weekly pull request for each ecosystem, uv, npm, the Actions and the images, of versions a week old at least.
- **Image attestations:** done. The pushed image carries BuildKit's provenance, in its full mode, and an SBOM, and the release signs the provenance through GitHub's attestations while the repository is public. The two tries load their builds into Docker, which holds no attestation, and stay without.
- **The access log is written twice:** done. uvicorn's access log is off, in the image's start and in the development commands, and `RequestLog` writes each request's line. A JSON formatter, which would replace the text lines that embed JSON, stays open.
- **Backups:** done. `python -m app.backup` writes a copy of the data directory while the server runs ([running.md](running.md#backup-and-restore)): it holds the write lock for milliseconds, links the photos and copies the database from a snapshot with SQLite's online backup, where `VACUUM INTO` would hold the lock for the whole copy.
- **The default port:** done. `compose.yaml` publishes port 8000 to the machine alone, and the install guide says how to open it to a network you trust.
- **Backend tests run serially.** pytest-xdist, with a seeded database copied per test as `migrated_database` is, would cut the two minutes.
- **The router:** `frontend/src/pages/ItemPage.tsx` reads React Router's internal `history.state.idx`. `BrowserRouter` stands where `createBrowserRouter` would allow `useBlocker`, which the capture review needs to ask before the person leaves.
- **Hygiene:**
  - `react-router-dom` is a v7 shim; import `react-router` instead.
  - `shadcn` is a devDependency that every `npm ci` installs; `npx` would do.
  - The confirmations are a `Dialog`, not an `AlertDialog`.

## Keep as is

- The SQLite discipline: WAL, the busy timeout, `lock_database()`, and no transaction open across a model call.
- The typed error contract in OpenAPI, with the frontend's generated types and `Record<ErrorCode, …>`, so that a new code fails `tsc`.
- The single `post()` with its error mapping.
- The app factory without import side effects.
- Tests without the network, each on its own copy of a database migrated once.
- The hardening of the import: the entry and size limits, the ZIP64 refusal, and names never used as paths.
- The `BodyLimit` before the sign-in check, the strict CSP and the security headers.
- Item handles with the grounding of the answers.
- Argon2id with the guess limit.
- The Dockerfile: base images pinned by digest, multi-arch, a non-root runtime and OCI labels.
- Actions pinned by commit.
- The frontend's single API client, its hand-written SSE reader, the chat's run kept across pages, and the lean dependencies.

## Sizes

| Area | Lines that could go |
|------|---------------------|
| Backend, sections 2 and 4's cheap steps, with the privacy check's ~1,400, which is gone | ~2,500 |
| Backend, the seal, which is gone | ~1,250 more |
| Frontend, section 3, with the picture pipeline's ~250, which are gone | ~450 |
| Release tooling | ~600 |
| Documents | the largest share, by splitting and trimming |
