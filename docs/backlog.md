# Backlog

This file holds work that is not scheduled into any stage. When an entry moves into a stage plan, delete it here. Paths refer to the current layout. After Stage 1 they sit under `frontend/`.

## Features

### Manual item entry

- **Why:** the PRD lists it as MVP item 3. Photo capture is currently the only way to add an item, and some belongings cannot practically be photographed.
- **History:** commit `d17e7df` added a manual form and route. Commit `61bd2fb` removed it, and the "+" button went straight to capture. The form, `src/features/inventory/AddItemForm.tsx`, is still in the tree but nothing uses it. It builds a blank `PendingItem` and renders `NewItemCard`, so it may be a starting point after it is checked against the current editor.
- **Writing items:**
  - Before Stage 3, save through `saveItemWithPhoto()`. An empty photo string is supported and simply stores no photo.
  - After Stage 3, save through the catalog API.
- **Open question:** `saveItemWithPhoto()` falls back to `createDetectedSnapshot(item)` when a new item has no `detected` value. For a manual item that would record the user's own values as "AI-detected". Decide whether manual items get no snapshot at all.
- **Tests:** when a plan schedules this work, it should allow a Playwright spec for the flow. The removed coverage from `d4b01ae` is a reference.

### Account recovery

- **Why:** an account is only a token ([ADR-0006](adr/0006-token-accounts.md)). Losing it loses the catalog unless the user kept an export.
- **Options:**
  - an optional passkey (WebAuthn) as a second way to sign in
  - an optional recovery email, at the cost of anonymity
- **Where to start:** any option needs an ADR that extends or supersedes ADR-0006.

### Durable assistant conversations (LangGraph)

- **Why:** the Stage 5 assistant is stateless ([ADR-0005](adr/0005-langchain-without-langgraph.md)). A conversation that survives a reload, or a step that waits for the user's approval, needs server-side state.
- **Where to start:** the draft design used a LangGraph graph with an `interrupt` for clarification, a SQLite checkpointer, and the endpoints `POST /api/assistant/threads` and `POST /api/assistant/threads/{id}/messages`. Using it means writing an ADR that supersedes ADR-0005.

## Recognition (after Stage 1 parity)

- **Tag count is checked before deduplication.** In `validation.ts` (and in the Python port) the 2–5 tag rule is checked before duplicates are removed, so an item can end up with a single tag. Either deduplicate first and then check the count, or loosen the lower bound. Update the golden validation cases in the same commit.
- **One invalid item fails the whole response.** Consider dropping invalid items and reporting how many were dropped. Stage 2's schema-valid rate shows how often this happens.

## Tests

- **Stale Playwright helpers.** `tests/utils/` has no spec that uses it, and `db-utils.ts` still types the removed `owner` and `usageHistory` fields. When the Stage 1 spec is written, keep only the helpers it needs, update them, and delete the rest.

## Dead code and cleanup

- `useCounterStore` in `src/store.ts` is unused example code.
- `AddItemForm.tsx`: reuse it or delete it once the manual-entry decision is made.
- `recharts` is used only by `src/components/ui/chart.tsx`, which nothing imports. Remove both. Deleting an unused generated shadcn component is allowed. Editing one is not.
- `src/assets/hero.png` and `src/assets/vite.svg` are Vite template leftovers that nothing references.
- There are two `cn` helpers. `src/lib/utils.ts` is the shadcn alias and has 29 importers. `src/utils/cn.ts` has 3. Switch those three to `@/lib/utils` and delete `src/utils/cn.ts`.
- The `<title>` in `index.html` is still `saccus-app`.

## Repository hygiene

- **Secret scanning:** an optional pre-commit hook, for example gitleaks, that blocks committed keys. It adds to the `.gitignore` rules; it does not replace them.
