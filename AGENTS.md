# AGENTS.md — Saccus

Instructions for coding agents working in this repository. Agent instructions live in `AGENTS.md` files, as many as the code needs ([ADR-0010](docs/adr/0010-agents-md-files.md)). This root file holds the rules for the whole repository. Each `AGENTS.md` has a `CLAUDE.md` shim that only imports it, and `.gemini/settings.json` points Gemini CLI to these files. Edit the `AGENTS.md` files, never the shims.

## Project

Saccus is a personal inventory. The user photographs their belongings, AI recognizes them, the user reviews and saves them, and the app tracks ownership cost and usage. It is a non-commercial project, built primarily for its author.

- **Today:**
  - The app is a React SPA at the repository root.
  - The catalog lives in the browser, in IndexedDB via Dexie. Settings live in `localStorage`.
  - The browser calls OpenRouter directly, using a key entered in Settings.
- **Next:** [Stage 1](docs/plans/stage-1-backend-recognition.md) moves the app into `frontend/`, adds a FastAPI `backend/`, and moves recognition and the OpenRouter key to the backend.

Until Stage 1 lands, the facts below describe the code as it is today.

| Document | Purpose |
|----------|---------|
| [docs/roadmap.md](docs/roadmap.md) | Stages, status, open decisions |
| [docs/plans/](docs/plans/) | One plan per stage. Work on a stage follows its plan. |
| [docs/adr/](docs/adr/) | Accepted decisions. They override `docs/prd.md` and older notes. |
| [docs/backlog.md](docs/backlog.md) | Unscheduled work, such as manual item entry |
| [docs/debt.md](docs/debt.md) | Provisional decisions and release blockers |
| [docs/course.md](docs/course.md) | Course requirements and where the plan covers them |

## Commands

Run these at the repository root. After Stage 1, run them in `frontend/`.

```bash
npm run dev            # Vite dev server on :5173
npm run dev-host       # same, exposed on the local network (phone camera testing)
npm run build          # tsc -b + vite build
npx tsc -b             # type check only
npm run lint           # biome check .
npm run format         # biome format --write .
npm run test:e2e -- <spec> -g "<test name>"   # Playwright, Chromium only
```

- Use `npx tsc -b` for type checks. `npx tsc --noEmit` checks nothing here, because `tsconfig.json` is a solution file with `"files": []`.
- As of 2026-09-23, `build` and `lint` already fail on `main`; step 1.0 of Stage 1 fixes that. Report failures that existed before your change instead of hiding them or claiming them as yours.

## Stack

- **App:** React 19, React Router 7, TypeScript 6 (strict), Vite 8, Biome 2
- **State and data:**
  - Zustand 5 for persisted settings
  - Dexie 4 with `dexie-react-hooks` for the catalog
  - TanStack Query 5 (only its provider is mounted so far)
- **Forms:** React Hook Form with Zod 4
- **UI:** shadcn/ui on Radix, Tailwind CSS 4, Lucide and Heroicons
- **AI:** `@openrouter/sdk` (removed in Stage 1)
- **Tests:** Playwright

## Code map

- `src/App.tsx`, `src/routes.ts`: the routes are
  - `/`: hub
  - `/inventory`: item list
  - `/inventory/capture`: photo → AI → review
  - `/inventory/item/:id`: detail and editing
  - `/settings`
- `src/pages/`: thin route components.
- `src/features/{capture,inventory,home,settings}/`: each feature's `index.ts` is its public API. Import other features through their barrel, not through deep paths.
- `src/components/app/`: app shell. `src/components/fields/`: reusable form fields. `src/components/ui/`: shadcn primitives.
- `src/db.ts`: the Dexie schema (v23) and the types `Item`, `ItemPhoto` and `AiRequestMeta`.
- `src/itemStore.ts`: every catalog read and write, and item normalization.
- `src/store.ts`: `useUserStore`, persisted as `user-storage` (v8). It has no `partialize`, so all state is persisted.
- `src/item*.ts`, `src/annualUsageFrequency.ts`, `src/usageFrequencyInput.ts`: domain types, constants and normalizers.
- `src/features/capture/services/`: the OpenRouter client and the recognition prompt, schema and validation. Stage 1 moves these to the backend.
- `src/utils/imageUtils.ts`: resize, rotate and crop.
- `public/service-worker.js`: offline caching of the app shell.

For anything not listed here, read the code rather than old notes.

## Data rules

- **No direct table access from UI code.** Read and write through `itemStore.ts`. Every item write goes through `saveItemWithPhoto()`, which:
  - normalizes the item
  - generates the 256 px thumbnail
  - writes `items` and `itemPhotos` in one transaction
- **Photos:** full photos live in `itemPhotos`. Lists use `item.thumbnail`, and detail views load the full photo. When you change photo behavior, check both paths.
- **Canvas work:** use `imageUtils.ts`. Never duplicate canvas logic in components.
- **Normalization:** normalize on read and on write with the domain helpers, such as `normalizeItemCategory`, `normalizeAnnualUsageFrequency`, `normalizeStoredIn` and the cost and date utilities, not with inline checks.
- **`item.detected`** is the AI snapshot frozen at capture by `createDetectedSnapshot()`. Keep that function in sync with `ItemDetectedFieldKeys` in `db.ts`.
- **Versioned persistence:**
  - Changing `Item` needs a Dexie version bump with an upgrade.
  - Changing persisted settings needs a `useUserStore` version bump with a migration.
- **Pitfalls:**
  - `purchaseDate === UNKNOWN_PURCHASE_DATE_VALUE` (`-1`) means the date is unknown. Check for it before any date math.
  - `annualUsageFrequency === 0` means the item is never used. Skip such items in cost-per-use.
  - `storedIn` must never equal the item's own ID.

**Adding or changing an item field** means updating the whole path, in this order:

1. `db.ts`: the type and a migration
2. `itemStore.ts`: `normalizeItem`, and `createDetectedSnapshot` if the field is AI-detected
3. the domain file
4. `features/inventory/itemFormSchema.ts`
5. the field component and `ItemEditorForm.tsx`
6. the matching `sections/*FormFields.tsx` draft helpers
7. `capturePreviewUtils.ts`: `getNormalizedFormValues` and `toEditingFormData`
8. `settings/storage/storageTransfer.ts`: import and export
9. `home/itemList/homeItemListUtils.ts`, if the field is sortable

## UI rules

- Keep the existing visual language, a fixed dark theme.
- shadcn/ui is the base for UI primitives. **Never edit `src/components/ui/`.** Wrap components instead.
- **Reusable field components** are controlled and value-based: `value` plus `onChange(value)`.
  - Their public props never expose DOM event or element types. Refs and events stay internal.
  - Parsing and formatting of typed inputs, such as money, stay separate from the typed value contract.
- Zod schemas live in schema files, never in UI components. Fields may receive `invalid` and `errorMessage` for presentation only.
- Give every new user-visible interactive element a stable kebab-case `data-test-id`.

## Tests

- **Do not add or update Playwright specs unless the active stage plan asks for them.** The Stage 1 plan asks for one.
- **Writing specs:**
  - Interact through visible controls and `data-test-id`. Playwright's `testIdAttribute` is set to `data-test-id`.
  - Reuse the helpers in `tests/utils/`.
  - Run the targeted spec. Broaden the run when you touch shared editor, storage, routing, image or IndexedDB code.
- **Current state:**
  - There are no specs yet.
  - `tests/utils/` is stale; see the backlog.
  - `tests/assets/` holds the synthetic demo photos.

## Backend direction (Stage 1 onward)

- Python and FastAPI live in `backend/`. `backend/AGENTS.md` will hold the details once it exists.
- Every AI provider call goes through the backend. The frontend never contacts OpenRouter and never sees a key ([ADR-0002](docs/adr/0002-recognition-on-backend.md)).
- From Stage 3a, an account is an anonymous token sent as `Authorization: Bearer`. Every endpoint requires it except account creation and the health check ([ADR-0006](docs/adr/0006-token-accounts.md)).
- From Stage 3a, the catalog lives in Postgres with pgvector ([ADR-0007](docs/adr/0007-postgres-pgvector.md)).
  - Only the backend connects to the database. The frontend calls only our API, never a database or a provider's SDK or API, such as `@supabase/supabase-js`.
  - Backend tests run against a real Postgres container, never SQLite.
- There is one recognition model, set by `RECOGNITION_MODEL`. Neither the API nor the UI offers model selection ([ADR-0003](docs/adr/0003-single-recognition-model.md)).
- Search and the assistant use LangChain, with `ChatOpenRouter` as the chat model ([ADR-0005](docs/adr/0005-langchain-without-langgraph.md)).
  - Never import `langgraph`. LangChain's agents run on it internally, and that is fine. Graphs, interrupts and checkpointers are out of scope.
  - Recognition stays a direct `httpx` call.
  - LangSmith tracing stays off.
- The API contract is `backend/openapi.json`. Frontend API types are generated from it.
- Adding any new external service requires an ADR.

## Secrets

- The OpenRouter key lives only in `backend/.env`, which is local and gitignored. **Never commit, print, `cat` or log it.** Never copy it into docs, code, tests, fixtures, commit messages or agent memory.
- Account tokens (`saccus_…`, from Stage 3a) are credentials too. Never put one in a URL, a log line, an error message, a fixture or an export. Tests create their tokens at runtime.
- Database credentials (`DATABASE_URL`, from Stage 3a) follow the same rules as the OpenRouter key.
- Commit only `.env.example` files, with empty values. `VITE_*` variables are bundled into the public frontend, so they must never hold secrets.
- Before every commit, `git grep -nE 'sk-or-v1-[0-9a-f]{16,}'` must return nothing.

## Working rules

- Keep changes scoped to the task, with no drive-by refactors. Prefer pragmatic code over abstraction.
- Do not use `any` or `@ts-ignore`. Fix the underlying cause.
- Do not add another state library beyond Zustand and TanStack Query without asking first.
- Write comments only when the *why* is not obvious.
- **Naming:**
  - PascalCase for component files
  - camelCase for utility and domain files
  - a `use` prefix for hooks
  - SCREAMING_SNAKE_CASE for top-level constants
- Write code, comments and docs in English.
- When a change makes a statement in this file wrong, update the file in the same change. When a change alters the plan, update `docs/` in the same change.

## Git

- A commit message is a summary line plus a description of the work done, and nothing else.
- Keep one coherent change per commit. Moves and renames go in commits separate from behavior changes.
- Never push automatically.
