# Backlog

This file holds work that is not scheduled into any stage. When an entry moves into a stage plan, delete it here. Paths are relative to the repository root.

*(On 2026-09-27 the author deleted four entries that will not happen in this project, so that the documents describe one system: account recovery with a passkey or an email, durable assistant conversations on LangGraph, multi-language search, and a managed Postgres such as Supabase. Each would need an ADR anyway, as ADR-0005, ADR-0006 and ADR-0007 say.)*

## Features

### Recognize one item again

- **Why:** the author suggested it on 2026-09-24. The [Stage 2](plans/stage-2-recognition-eval.md#decision-rule-and-candidates) model choice rests on the boxes, because they are the slowest thing to fix by hand. When an item's name or description comes out poorly, the user could ask to recognize that one item again and keep its box.
- **Where to start:** decide what the model gets, such as the crop of the item's box. The Stage 2 eval measures only whole photos, so this needs its own check.

### Edit conflicts between devices

- **Why:** from Stage 3a, two devices that edit the same item overwrite each other, and the last save wins without a warning ([Known limits](plans/stage-3-catalog-storage.md#known-limits) of Stage 3).
- **Where to start:** a version check on `PUT /api/items/{id}`, such as `If-Match` with the `lastEditedTime` that the client last read, and 409 when it differs. The UI then needs a way to show the conflict and let the user choose.

### More assistant tools

- **Why:** the course asks for at least three tools ([course.md](course.md)). Stage 5 meets that with `search_catalog`, `list_catalog`, `search_knowledge_base` and `summarize_catalog`. Further tools are decided once those work.
- **Candidates:**
  - an ownership-cost calculation, per use and per year. It must handle an unknown purchase date (`-1`) and never-used items (`annualUsageFrequency === 0`).
  - an item's price, age and usage in what `search_catalog` and `list_catalog` return, or a tool for one item's details. In the Stage 5 local check of 2026-09-27, "Which of those is the most expensive?" got no answer, because the tools return no prices.
  - *(Catalog statistics, the other candidate, moved into Stage 5 as `summarize_catalog` on 2026-09-27, in the place of the weather tool.)*
- **Where to start:** after Stage 5. Like the Stage 5 tools, a new tool only reads, and its account comes from the request.

### Keep the assistant's conversation across pages

- **Why:** the chat page keeps the conversation in its state ([Stage 5](plans/stage-5-assistant.md), section 5.5). Opening a cited item's page and coming back starts an empty chat, which the Stage 5 local check of 2026-09-27 ran into.
- **Where to start:** a store for the conversation, as the inventory keeps its state, and a way to start a new conversation on purpose.

### Two small things from the Stage 6 journey

- **Why:** the Stage 6 journey review of 2026-09-27 ([plan](plans/stage-6-release.md), section 6.2) saw two things that a reviewer may notice. After "Add N Items" the catalog opens scrolled far down, at the scroll position of the review, because nothing scrolls to the top on that navigation. And when the picked file is not an image, the alert says that the camera could not provide a photo, though no camera was involved.
- **Where to start:** a scroll to the top when the capture review navigates to the catalog, in `frontend/src/features/capture/CapturePreview.tsx`, and a second wording in `handleStartCapture` of `frontend/src/pages/InventoryPage.tsx` for a file that cannot be read as an image.

### A daily limit per account

- **Why:** [Stage 3b](plans/stage-3-catalog-storage.md) proposed a bound on the requests that call a model, per account and day, as the course's optional rate-limiting task ([course.md](course.md)). On 2026-09-28 the author decided to run without a limit for now, and the limit left the stage. The key's small prepaid balance stays the hard cap on spending ([debt.md](debt.md#abuse-and-spending-limits)).
- **The design, as decided while detailing 3b:** count the account's `usage_records` of the UTC day, which are the billed calls that Settings already shows, so an assistant question counts each of its model calls, and every saved item its embedding. The number is a setting. A dependency after `require_client_header` counts and commits, and refuses `POST /api/recognize`, `POST /api/items/duplicates` and `POST /api/assistant/messages` with 429 and a code of its own before any model call. A save at the limit keeps the item and skips its embedding in `embed_item`, with a log line, for the backfill. The seed and the backfill stay unlimited. The frontend adds the code to its maps in `src/api/client.ts`, `src/features/capture/services/recognitionApi.ts` and `src/features/assistant/assistantApi.ts`, and an explicit branch for the duplicate check, whose error has no map.
- **Where to start:** `backend/app/dependencies.py` for the dependency, `backend/app/usage/service.py` for the count, `backend/app/search/index.py` for the save. The DB-less tests override the dependency in `without_accounts()` of `backend/tests/conftest.py`.

## Repository hygiene

- **Secret scanning:** an optional pre-commit hook, for example gitleaks, that blocks committed keys. It adds to the `.gitignore` rules; it does not replace them.
