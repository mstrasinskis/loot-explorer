# AGENTS.md — frontend

Rules for the React app in `frontend/`. The [root AGENTS.md](../AGENTS.md) holds the rules for the whole repository, and this file never repeats them.

## Commands

Run these in `frontend/`.

```bash
npm run dev            # Vite dev server on :5173
npm run dev-host       # same, exposed on the local network (phone camera testing)
npm run build          # tsc -b + vite build
npx tsc -b             # type check only
npm run lint           # biome check .
npm run format         # biome format --write .
npm run api:types      # regenerate src/api/schema.gen.ts from ../backend/openapi.json
npm run test:e2e -- <spec> -g "<test name>"   # Playwright, Chromium only
```

Use `npx tsc -b` for type checks. `npx tsc --noEmit` checks nothing here, because `tsconfig.json` is a solution file with `"files": []`.

The dev server proxies `/api` to the backend at `http://127.0.0.1:8000`. `npm run dev-host` exposes that proxy, and with it the backend's OpenRouter credits, to the local network. Use it only on a trusted network.

`VITE_API_BASE_URL` in `.env` points the app at a backend on another origin instead. See `.env.example`.

## Stack

- **App:** React 19, React Router 7, TypeScript 6 (strict), Vite 8, Biome 2
- **State and data:**
  - Zustand 5 for persisted settings and the account token
  - TanStack Query 5 for API reads and writes. The catalog goes through the hooks in `src/itemQueries.ts`.
  - No browser database: the catalog lives on the backend, and TanStack Query caches it in memory only.
- **Forms:** React Hook Form with Zod 4
- **UI:** shadcn/ui on Radix, Tailwind CSS 4, Lucide and Heroicons
- **API types:** openapi-typescript. It declares a peer dependency on TypeScript 5, so `overrides` in `package.json` gives it the project's TypeScript 6. Remove the override once a release accepts TypeScript 6.
- **Tests:** Playwright

## Code map

- `src/App.tsx`, `src/routes.ts`: the routes are
  - `/`: hub
  - `/inventory`: item list
  - `/inventory/capture`: photo → AI → review
  - `/inventory/item/:id`: detail and editing
  - `/settings`

  `AccountGate` renders the start screen instead of the routes while no token is stored, or after the server rejected it.
- `src/pages/`: thin route components.
- `src/features/{account,capture,inventory,home,settings}/`: each feature's `index.ts` is its public API. Import other features through their barrel, not through deep paths.
  - `account/`: the start screen, which creates a catalog or opens one by its token, `AccountGate`, `TokenField` and `useAccount()`.
  - `home/`: the item list on `/inventory`, with the search bar. `itemListHistory.ts` keeps the search in the list's history entry state, never in the URL. An item opened from the list marks its own entry, and its back button then goes back to the list's entry, which brings the search back.
  - `capture/`: the capture review. It asks `POST /api/items/duplicates` which stored items the pending ones may be, and never while it saves, because each save refreshes the item queries.
- `src/components/app/`: app shell, and `LoadError`, the failed-load message with a retry button. `src/components/fields/`: reusable form fields. `src/components/ui/`: shadcn primitives.
- `src/itemTypes.ts`: the types `Item` and `ItemDetectedFields`.
- `src/itemStore.ts`: every catalog read and write, through the item API, and item normalization.
- `src/itemQueries.ts`: the TanStack Query hooks over `itemStore.ts` and `api/searchApi.ts`.
  - Every item query key starts with `ITEM_QUERY_KEY`, and the mutation hooks invalidate it.
    - A successful delete leaves out the deleted item's own queries. Its page is still open, and their refetch would get 404.
  - The search and the duplicate check are billed model calls, so they set `staleTime: Infinity`. Only a catalog write or a retry asks again.
  - The full photos have keys of their own, outside `ITEM_QUERY_KEY`, so that saving an item's fields does not download its photo again. The save hook updates that cache after an upload.
- `src/store.ts`: `useUserStore`, persisted as `user-storage` (v10). It has no `partialize`, so all state is persisted, `accountToken` included.
- `src/item*.ts`, `src/annualUsageFrequency.ts`, `src/usageFrequencyInput.ts`: domain types, constants and normalizers.
- `src/features/capture/services/recognitionApi.ts`: `analyzeImage()`, which sends `POST /api/recognize` through `apiRequest()` and maps error codes to user-facing messages. The backend records the usage of each billed request, and Settings reads it from `GET /api/usage`.
- `src/api/`: the backend API.
  - `client.ts`: `apiRequest()`, which adds `X-Requested-With` and the stored token to every request and returns the JSON body, and `apiRequestBlob()`, which returns the body as a blob, such as a photo. An error response throws `ApiRequestError`, with the status and `code`, and a missing response throws `ServerUnreachableError`. A 401 to the stored token calls `rejectAccountToken()`.
  - `searchApi.ts`: `searchItems()`, for `POST /api/search`, and `findDuplicates()`, for `POST /api/items/duplicates`.
  - `authState.ts`: every change of the stored token, from creating a catalog to signing out. `useAuthState` holds, in memory only, whether the server rejected the token and the new catalog whose token the start screen still shows.
  - `queryClient.ts`: the app's `QueryClient`, at module level, so that code outside React can clear the cache. Queries retry network errors and 5xx responses, never 4xx.
  - `schema.gen.ts`: the types generated from `../backend/openapi.json`. Never edit it by hand. Biome skips it.
  - `contractChecks.ts`: type-level checks that the API's recognition enums equal the frontend's own unions, so a drift fails `tsc`.
- `src/utils/imageUtils.ts`: resize, rotate and crop, and data URL conversion.
- `src/vite-env.d.ts`: the types of the `VITE_` variables. Declare every new one there.
- `public/service-worker.js`: offline caching of the app shell. It never handles `/api/` requests.
- `scripts/exportNormalizationGolden.mjs`: writes the golden fixtures that the backend's normalization parity tests compare against. See `../backend/tests/fixtures/golden/README.md`.

For anything not listed here, read the code rather than old notes.

## Data rules

- **No direct API calls for the catalog from UI code.** Components read the catalog through the query hooks in `itemQueries.ts` and write through its mutation hooks, which call `itemStore.ts`.
  - A write that bypasses the mutation hooks invalidates `ITEM_QUERY_KEY` itself. Otherwise the screens keep showing stale data.
- Every item write goes through `saveItemWithPhoto()`:
  - It sends the item with `PUT /api/items/{id}`, and a photo with `PUT /api/items/{id}/photo`. The server normalizes the item and makes the 256 px thumbnail.
  - An empty photo leaves the stored photo alone, and the save hook sends none when the photo equals the cached one.
  - A new item is written before its photo. A stored item gets its photo first, so that a failed upload leaves the item as it was.
- **Photos:** a full photo comes from `GET /api/items/{id}/photo` and is kept as a data URL. Lists and the capture screen's similar items use `item.thumbnail`, and only the item page loads the full photo. When you change photo behavior, check both paths.
- **Failures:** a failed load shows `LoadError` with a retry button. A failed save or delete shows an alert and stays on the screen, so the user's input is not lost.
- **Canvas work:** use `imageUtils.ts`. Never duplicate canvas logic in components.
- **Normalization:** normalize on read and on write with the domain helpers, such as `normalizeItemCategory`, `normalizeAnnualUsageFrequency`, `normalizeStoredIn` and the cost and date utilities, not with inline checks.
  - `../backend/app/catalog/normalization.py` ports `normalizeItem()`, `createDetectedSnapshot()` and the helpers they call. After changing one of them, run `node scripts/exportNormalizationGolden.mjs` and update the port in the same commit, or the backend's parity tests fail.
- **`item.detected`** is the AI snapshot frozen at capture by `createDetectedSnapshot()`. Keep that function in sync with `ItemDetectedFieldKeys` in `itemTypes.ts`.
- **Versioned persistence:** changing persisted settings needs a `useUserStore` version bump with a migration. `Item` changes go through the backend, whose checklist is in `../backend/AGENTS.md`.
- **Pitfalls:**
  - `purchaseDate === UNKNOWN_PURCHASE_DATE_VALUE` (`-1`) means the date is unknown. Check for it before any date math.
  - `annualUsageFrequency === 0` means the item is never used. Skip such items in cost-per-use.
  - `storedIn` must never equal the item's own ID.

**Adding or changing an item field** means updating the whole path, in this order:

1. `itemTypes.ts`: the type
2. `itemStore.ts`: `normalizeItem`, and `createDetectedSnapshot` if the field is AI-detected
3. the domain file
4. `features/inventory/itemFormSchema.ts`
5. the field component and `ItemEditorForm.tsx`
6. the section dialog in `sections/`, its draft helpers in `sections/*FormFields.tsx` where the section has them, and the section schema in `sections/sectionFormSchemas.ts`
7. `capturePreviewUtils.ts`: `getNormalizedFormValues` and `toEditingFormData`
8. `home/itemList/homeItemListUtils.ts`, if the field is sortable
9. the backend, which stores the items: its checklist is in `../backend/AGENTS.md`

## UI rules

- Keep the existing visual language, a fixed dark theme.
- shadcn/ui is the base for UI primitives. **Never edit `src/components/ui/`.** Wrap components instead.
- **Reusable field components** are controlled and value-based: `value` plus `onChange(value)`.
  - Their public props never expose DOM event or element types. Refs and events stay internal.
  - Parsing and formatting of typed inputs, such as money, stay separate from the typed value contract.
- Zod schemas live in schema files, never in UI components. Fields may receive `invalid` and `errorMessage` for presentation only.
- Give every new user-visible interactive element a stable kebab-case `data-test-id`.

## Tests

- **Do not add or update Playwright specs unless the active stage plan asks for them.** Stage 1 added the recognition spec, Stage 3a the start screen spec, and Stage 4 the search spec.
- **Writing specs:**
  - Interact through visible controls and `data-test-id`. Playwright's `testIdAttribute` is set to `data-test-id`.
  - Reuse the helpers in `tests/utils/`.
  - Run the targeted spec. Broaden the run when you touch shared editor, catalog, routing or image code.
- **Current state:**
  - Every spec mocks the API with `page.route`, so none needs a backend.
  - `tests/capture-recognition.spec.ts` covers recognition, the duplicate warning and the usage statistics. Before each test it stores a token and mocks `GET /api/items` and `POST /api/items/duplicates`, which the capture screen calls. The glob `**/api/items` does not match the second. Each test mocks `/api/recognize`, or `/api/usage` for the statistics.
  - `tests/inventory-search.spec.ts` covers the search bar: the results with their order and summary, clearing, Back from an item, no results, and a failed search. It mocks the item list and `/api/search`, and for the item page, the item and its photo.
  - `tests/account-start.spec.ts` covers the start screen: creating a catalog, a known and an unknown token, and the notice after a 401. Where a test opens Settings, it mocks `/api/usage` too.
  - `tests/utils/account-utils.ts` has `makeToken()`, which generates a token at run time, and `storeAccountToken()`, which stores it before the app loads. A spec that opens the app past the start screen needs both.
  - `tests/utils/photo-utils.ts` has `uploadPhoto()`, which sends a file through the file chooser.
  - `tests/utils/item-utils.ts` has `makeApiItem()`, a stored item as the API returns it.
  - A failed query shows its error only after the query client's three retries, about seven seconds, so such a test waits longer.
  - `tests/assets/` holds the synthetic demo photos.

## API rules

- The API types come only from `src/api/schema.gen.ts`. When `../backend/openapi.json` changes, run `npm run api:types` and commit the regenerated file with the change.
- The generated file is committed, so a copy of `frontend/` builds without `backend/`.
- Send every API request through `apiRequest()` or `apiRequestBlob()` in `src/api/client.ts`, never through `fetch` directly.
- The frontend owns every user-facing error text and picks it by the error `code`. Never show the API's `message`, which is for developers.
- The frontend calls only our API. Biome's `noRestrictedImports` rule rejects `@supabase/**` imports ([ADR-0007](../docs/adr/0007-postgres-pgvector.md)).

## Code rules

- Do not use `any` or `@ts-ignore`. Fix the underlying cause.
- Do not add another state library beyond Zustand and TanStack Query without asking first.
- **Naming:**
  - PascalCase for component files
  - camelCase for utility and domain files
  - a `use` prefix for hooks
  - SCREAMING_SNAKE_CASE for top-level constants
