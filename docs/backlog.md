# Backlog

This file holds work that is not scheduled into any stage. When an entry moves into a stage plan, delete it here. Paths are relative to the repository root.

*(On 2026-09-27 the author deleted four entries that will not happen in this project, so that the documents describe one system: account recovery with a passkey or an email, durable assistant conversations on LangGraph, multi-language search, and a managed Postgres such as Supabase. Each would need an ADR anyway, as ADR-0005, ADR-0006 and ADR-0007 say. On 2026-09-28 Stage 7 took up the managed Postgres after all, for the cloud, with [ADR-0013](adr/0013-render-and-supabase.md): Supabase, used as plain Postgres.)*

## Features

### Recognize one item again

- **Why:** the author suggested it on 2026-09-24. The [Stage 2](plans/stage-2-recognition-eval.md#decision-rule-and-candidates) model choice rests on the boxes, because they are the slowest thing to fix by hand. When an item's name or description comes out poorly, the user could ask to recognize that one item again and keep its box.
- **Where to start:** decide what the model gets, such as the crop of the item's box. The Stage 2 eval measures only whole photos, so this needs its own check.

### Edit conflicts between devices

- **Why:** from Stage 3a, two devices that edit the same item overwrite each other, and the last save wins without a warning ([Known limits](plans/stage-3-catalog-storage.md#known-limits) of Stage 3).
- **Where to start:** a version check on `PUT /api/items/{id}`, such as `If-Match` with the `lastEditedTime` that the client last read, and 409 when it differs. The UI then needs a way to show the conflict and let the user choose.

### More assistant tools

- **Why:** the course asks for at least three tools. Stage 5 meets that with `search_catalog`, `list_catalog`, `search_knowledge_base` and `summarize_catalog`. Further tools are decided once those work.
- **Candidates:**
  - an ownership-cost calculation, per use and per year. It must handle an unknown purchase date (`-1`) and never-used items (`daysBetweenUses === 0`).
  - an item's age in what `search_catalog` and `list_catalog` return, with the date of today in the prompt, or a tool for one item's details. *(Their results hold the price, the upkeep and how often an item is used since 2026-09-30. In the Stage 5 local check of 2026-09-27, "Which of those is the most expensive?" had got no answer, because the tools returned no prices.)*
  - *(Catalog statistics, the other candidate, moved into Stage 5 as `summarize_catalog` on 2026-09-27, in the place of the weather tool.)*
- **Where to start:** after Stage 5. Like the Stage 5 tools, a new tool only reads, and its account comes from the request.

### Keep the assistant's conversation across pages

- **Why:** the chat keeps the conversation in its state ([Stage 5](plans/stage-5-assistant.md), section 5.5). Since 2026-09-28 a cited item opens over the chat and keeps it, but the capture screen, Settings and a reload still start an empty chat, which the Stage 5 local check of 2026-09-27 ran into.
- **Where to start:** a store for the conversation, and a way to start a new conversation on purpose.

### A wrong alert for a file that is not an image

- **Why:** the Stage 6 journey review of 2026-09-27 ([plan](plans/stage-6-release.md), section 6.2) saw that when the picked file is not an image, the alert says that the camera could not provide a photo, though no camera was involved. The review's other finding, the catalog opening scrolled far down after "Add N Items", went with the item list on 2026-09-28.
- **Where to start:** a second wording in `handleStartCapture` of `frontend/src/features/capture/CaptureButton.tsx` for a file that cannot be read as an image.

### A daily limit per account

- **Why:** [Stage 3b](plans/stage-3-catalog-storage.md) proposed a bound on the requests that call a model, per account and day, as the course's optional rate-limiting task. On 2026-09-28 the author decided to run without a limit for now, and the limit left the stage. The key's small prepaid balance stays the hard cap on spending ([debt.md](debt.md#abuse-and-spending-limits)).
- **The design, as decided while detailing 3b:** count the account's `usage_records` of the UTC day, which are the billed calls that Settings already shows, so an assistant question counts each of its model calls, and every saved item its embedding. The number is a setting. A dependency after `require_client_header` counts and commits, and refuses `POST /api/recognize`, `POST /api/items/duplicates` and `POST /api/assistant/messages` with 429 and a code of its own before any model call. A save at the limit keeps the item and skips its embedding in `embed_item`, with a log line, for the backfill. The seed and the backfill stay unlimited. The frontend adds the code to its maps in `src/api/client.ts`, `src/features/capture/services/recognitionApi.ts` and `src/features/assistant/assistantApi.ts`, and an explicit branch for the duplicate check, whose error has no map.
- **Where to start:** `backend/app/dependencies.py` for the dependency, `backend/app/usage/service.py` for the count, `backend/app/search/index.py` for the save. The DB-less tests override the dependency in `without_accounts()` of `backend/tests/conftest.py`.

### Names for the form fields

- **Why:** in the cloud's check 5 of 2026-09-30 ([deployment.md](deployment.md#checks)), Chrome's DevTools listed seven issues at the info level, each "A form field element should have an id or name attribute". They break nothing, but autofill and password managers recognize a field by its name. The screenshot did not show which fields they were. In the code, the chat's textarea has neither, and Radix's `Select`, `RadioGroup` and `Slider` put a hidden native input in the form they sit in, named only by the component's `name` prop.
- **Where to start:** a `name` for the `Textarea` in `frontend/src/features/assistant/AssistantChat.tsx`, and for the Radix fields in `frontend/src/components/fields/SelectField.tsx`, `frontend/src/components/fields/ColorSelectField.tsx`, `frontend/src/features/inventory/ItemMaterialSelectField.tsx` and `frontend/src/features/inventory/DaysBetweenUsesField.tsx`. Then the Issues panel, on the chat and on a review of a photo, must list none.

## Operations

### Backups of the cloud's photos

- **Why:** the photos in the Supabase bucket have no backup. Supabase's database backups hold only the objects' metadata, and the runbook's dump holds only the tables ([deployment.md](deployment.md#backups)). A lost bucket loses every photo, while the items keep their thumbnails.
- **Where to start:** a command in `backend/` that lists each account's folder through the Storage API, as `SupabasePhotoStore` does when it deletes an account, and downloads the objects into the layout of `PHOTO_DIR`, to run with the dump. It spends nothing, and its tests can use the Storage fake of `backend/tests/test_supabase_photos.py`.

### Verify the database's certificate

- **Why:** `ssl=require` in the cloud's `DATABASE_URL` encrypts the connection to Supabase, but does not check the server's certificate. Someone in the network path could pose as the database and ask the backend for its password ([deployment.md](deployment.md#supabase)).
- **Where to start:** Supabase's root certificate, which its database settings offer for download, shipped in the image, and `ssl=verify-full` with asyncpg pointed at the certificate. A check against a server with a certificate of another authority would show that the connection is refused.

### Health checks in the request log

- **Why:** Render requests `GET /api/health`, the `healthCheckPath` of `render.yaml`, every five seconds, and each request writes two lines: the JSON line of `log_request` in `backend/app/main.py`, and uvicorn's access line. On 2026-09-30 the tail of the cloud's log held nothing else, so the runbook's check 9 has to search the log ([deployment.md](deployment.md#checks)).
- **Where to start:** skip both lines of a health check that answered 200, and keep those of one that failed, the case that Render's checks exist for: in `log_request`, and with a filter on uvicorn's access logger, to which `_configure_logging` in the same file already adds the token filter. The backend README's [Logs](../backend/README.md#logs) section then names the exception.

## Repository hygiene

- **Secret scanning:** an optional pre-commit hook, for example gitleaks, that blocks committed keys. It adds to the `.gitignore` rules; it does not replace them.
