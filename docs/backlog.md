# Backlog

This file holds work that is not scheduled into any stage. When an entry moves into a stage plan, delete it here. Paths are relative to the repository root.

## Features

### Manual item entry

- **Why:** the PRD lists it as MVP item 3. Photo capture is currently the only way to add an item, and some belongings cannot practically be photographed.
- **History:** commit `d17e7df` added a manual form and route. Commit `61bd2fb` removed it, and the "+" button went straight to capture. The form, `frontend/src/features/inventory/AddItemForm.tsx`, stayed in the tree unused until it was deleted after Stage 3a. It built a blank `PendingItem` and rendered `NewItemCard`, so it may be a starting point after it is checked against the current editor. `git show e437b07:frontend/src/features/inventory/AddItemForm.tsx` prints its last version.
- **Writing items:**
  - Before Stage 3, save through `saveItemWithPhoto()`. An empty photo string is supported and simply stores no photo.
  - After Stage 3, save through the catalog API.
- **Open question:** `saveItemWithPhoto()` falls back to `createDetectedSnapshot(item)` when a new item has no `detected` value. For a manual item that would record the user's own values as "AI-detected". Decide whether manual items get no snapshot at all.
- **Tests:** when a plan schedules this work, it should allow a Playwright spec for the flow. The removed coverage from `d4b01ae` is a reference.

### Recognize one item again

- **Why:** the author suggested it on 2026-09-24. The [Stage 2](plans/stage-2-recognition-eval.md#decision-rule-and-candidates) model choice rests on the boxes, because they are the slowest thing to fix by hand. When an item's name or description comes out poorly, the user could ask to recognize that one item again and keep its box.
- **Where to start:** decide what the model gets, such as the crop of the item's box. The Stage 2 eval measures only whole photos, so this needs its own check.

### Edit conflicts between devices

- **Why:** from Stage 3a, two devices that edit the same item overwrite each other, and the last save wins without a warning ([Known limits](plans/stage-3-catalog-storage.md#known-limits) of Stage 3).
- **Where to start:** a version check on `PUT /api/items/{id}`, such as `If-Match` with the `lastEditedTime` that the client last read, and 409 when it differs. The UI then needs a way to show the conflict and let the user choose.

### Account recovery

- **Why:** an account is only a token ([ADR-0006](adr/0006-token-accounts.md)). Losing it loses the catalog unless the user kept an export.
- **Options:**
  - an optional passkey (WebAuthn) as a second way to sign in
  - an optional recovery email, at the cost of anonymity
- **Where to start:** any option needs an ADR that extends or supersedes ADR-0006.

### Durable assistant conversations (LangGraph)

- **Why:** the Stage 5 assistant is stateless ([ADR-0005](adr/0005-langchain-without-langgraph.md)). A conversation that survives a reload, or a step that waits for the user's approval, needs server-side state.
- **Where to start:** the draft design used a LangGraph graph with an `interrupt` for clarification, a SQLite checkpointer, and the endpoints `POST /api/assistant/threads` and `POST /api/assistant/threads/{id}/messages`. Using it means writing an ADR that supersedes ADR-0005. With the catalog in Postgres ([ADR-0007](adr/0007-postgres-pgvector.md)), the Postgres checkpointer (`langgraph-checkpoint-postgres`) would replace the SQLite one.

### More assistant tools

- **Why:** the course asks for at least three tools ([course.md](course.md)). Stage 5 meets that with `search_catalog`, `search_knowledge_base` and `get_weather`. Further tools are decided once those work.
- **Candidates:**
  - an ownership-cost calculation, per use and per year. It must handle an unknown purchase date (`-1`) and never-used items (`annualUsageFrequency === 0`).
  - catalog statistics, such as counts by category and location, and rarely used items
- **Where to start:** after Stage 5. Like the Stage 5 tools, a new tool only reads, and its account comes from the request.

### Multi-language search and assistant

- **Why:** the catalog and the knowledge base are English only for now (D4 in the [roadmap](roadmap.md)).
- **Why not now:** good quality needs a multilingual embedding model, a full-text configuration per language, the knowledge base in each language or cross-lingual retrieval, and eval queries in each language.
- **Where to start:** revisit D4. Add queries in the new language to the Stage 4 eval before changing anything else.

## Dead code and cleanup

- `useCounterStore` in `frontend/src/store.ts` is unused example code.
- The `inlineSections` and `showIgnoreButton` props of `frontend/src/features/capture/preview/NewItemCard.tsx` served only the deleted `AddItemForm.tsx`. Reuse them for manual entry or remove them once that decision is made.
- `recharts` is used only by `frontend/src/components/ui/chart.tsx`, which nothing imports. Remove both. Deleting an unused generated shadcn component is allowed. Editing one is not.
- `frontend/src/assets/hero.png` and `frontend/src/assets/vite.svg` are Vite template leftovers that nothing references.
- There are two `cn` helpers. `frontend/src/lib/utils.ts` is the shadcn alias and has 29 importers. `frontend/src/utils/cn.ts` has 3. Switch those three to `@/lib/utils` and delete `frontend/src/utils/cn.ts`.
- The `<title>` in `frontend/index.html` is still `saccus-app`.

## Deployment

### Managed Postgres (for example Supabase)

- **Why:** a managed database takes backups and upgrades off the operator. Keeping this move open was one reason for choosing Postgres ([ADR-0007](adr/0007-postgres-pgvector.md)).
- **Fixed by ADR-0007:**
  - The service is used as plain Postgres through `DATABASE_URL`.
  - The browser never talks to it. The frontend makes no `supabase-js`, REST, Realtime, Auth or Storage calls, and never receives storage URLs.
  - Authorization stays in the backend ([ADR-0006](adr/0006-token-accounts.md)), so row-level security is not needed.
- **Where to start:** write an ADR for the new external service. It also covers part of D3: the operator, the region and backups. Check these at that time:
  - **Connection mode:** a long-running server needs the direct connection or the session pooler. Supabase's transaction pooler does not support prepared statements, so asyncpg's statement cache would have to be turned off.
  - **Network:** Supabase offered its direct connection only over IPv6, with IPv4 as a paid add-on. Check that the host can reach it.
  - **pgvector version:** the provided version must be 0.8 or later if iterative scans are needed.
  - **Free tier:** the database size limit, and whether idle projects are paused.
  - **Photos:** full photos are files. Moving them means object storage, such as Supabase Storage or any S3-compatible service, still reached only by the backend.

## Repository hygiene

- **Secret scanning:** an optional pre-commit hook, for example gitleaks, that blocks committed keys. It adds to the `.gitignore` rules; it does not replace them.
