# CLAUDE.md — Saccus App

## Project Overview

Saccus is a local-first React SPA for tracking personal physical belongings. Users add items via AI photo analysis (Gemini), see cost/usage statistics, and manage their inventory. No backend — all data lives in the browser (IndexedDB + localStorage).

**Tech stack:**
- React 19.2.4, React Router 7.14.0, TypeScript 6.0.2
- Vite 8.0.4 (build/dev), ESLint 9.39.4
- Zustand 5.0.12 (global state), TanStack Query 5.99.0 (async data)
- Dexie 4.4.2 / dexie-react-hooks (IndexedDB), localStorage for settings
- shadcn/ui + Radix UI primitives, Tailwind CSS 4.2.2, Lucide + Heroicons
- React Hook Form 7.74.0 + Zod 4.3.6 (forms/validation)
- @google/genai 1.49.0 (Gemini API — only external service)
- Visx (charts in dashboard view)
- Playwright 1.59.1 (e2e tests, Chromium only)

---

## Architecture

### Design approach

Feature-based / Domain-Driven Design. Features own their components, services, and local utils. Domain-layer files (`db.ts`, `store.ts`, `itemStore.ts`, domain value-objects) stay at `src/` root because they are shared cross-cutting foundations — moving them into a single feature would invert the dependency direction.

**Architectural decisions:**
- `src/features/[name]/index.ts` is the public API of each feature — import from the barrel, not from deep paths, unless inside the same feature.
- `src/pages/` contains thin route-level components that assemble features and app-shell components.
- `src/components/` contains only truly generic, reusable UI: `app/` (header/shell), `fields/` (generic form fields), `ui/` (shadcn primitives).
- Domain files at root (`itemCategory.ts`, `itemColor.ts`, `db.ts`, `store.ts`, etc.) are shared by multiple features and imported directly — they do not belong to any single feature.
- Features may reference each other's barrels (`../inventory`, `../capture`) when there is a genuine cross-feature dependency.

### Directory structure

```
src/
├── main.tsx                 # Entry point, mounts App, registers SW
├── App.tsx                  # BrowserRouter, 4 routes, QueryClientProvider
├── index.css                # Tailwind v4 @theme, @font-face, base styles
├── db.ts                    # Dexie schema (v22), all types (Item, ItemPhoto, AiRequestMeta), migrations
├── store.ts                 # Zustand stores: useUserStore, useHomeFiltersStore, useCounterStore
├── itemStore.ts             # All IndexedDB CRUD: getItemById, getAllItems, saveItemWithPhoto, etc.
│
├── pages/                   # Thin route-level components — assemble features + app shell
│   ├── HomePage.tsx         # / — navigation hub with links to Inventory, Quests, Skills
│   ├── InventoryPage.tsx    # /inventory — scroll detection, camera FAB, assembles HomeItemList
│   ├── QuestsPage.tsx       # /quests — placeholder
│   ├── SkillsPage.tsx       # /skills — placeholder
│   ├── ItemPage.tsx         # /item/:id — wraps ItemDetail with AppHeader/BackLink
│   ├── SettingsPage.tsx     # /settings — wraps Settings with AppHeader/BackLink
│   └── (CapturePreview is standalone, no wrapper needed)
│
├── features/
│   ├── capture/             # Photo capture → AI analysis → pending items
│   │   ├── index.ts         # Public API: CapturePreview (default), PendingItem, capturePreviewUtils
│   │   ├── CapturePreview.tsx
│   │   ├── CameraTest.tsx
│   │   ├── preview/         # CaptureEditorModal, NewItemCard, capturePreviewUtils, types
│   │   └── services/
│   │       ├── gemini.ts    # analyzeImage() — Gemini API client
│   │       └── gemini/      # constants, prompt, schema, types, validation
│   │
│   ├── inventory/           # Item viewing, editing, field components
│   │   ├── index.ts         # Public API: ItemDetail (default), chips, ItemAvatar, ItemFormData
│   │   ├── ItemDetail.tsx
│   │   ├── ItemEditorForm.tsx
│   │   ├── itemFormSchema.ts
│   │   ├── [30 item field/chip components]
│   │   └── sections/        # BasicSection*, CostUsageSection*, PhysicalSection*, sectionEditUtils
│   │
│   ├── home/                # Inventory list, search/sort, statistics dashboard
│   │   ├── index.ts         # Public API: HomeItemList (default), SortCriterion, SortDirection
│   │   ├── HomeItemList.tsx
│   │   ├── itemList/        # HomeItemCard, HomeItemTable, HomeSearchBar, HomeSortControls,
│   │   │                    # homeItemListUtils, useIsCompactViewport
│   │   └── dashboard/       # 31 chart/stat card components
│   │
│   └── settings/            # App settings
│       ├── index.ts         # Public API: Settings (default)
│       ├── Settings.tsx
│       ├── [SettingsAiStatsSection, SettingsConfigSection, SettingsDevTools, SettingsStorageSection]
│       ├── settingsConfigSchema.ts
│       └── storage/         # storageTransfer.ts (import/export logic)
│
├── components/
│   ├── app/                 # AppHeader, BackLinkButton, AppDialog, AppSearchSheet
│   ├── fields/              # Reusable form fields (SelectField, TextField, SliderField, etc.)
│   └── ui/                  # shadcn/ui primitives — DO NOT MODIFY DIRECTLY
│
├── hooks/                   # useAppDialog, useBackOnEscape, useCamera, useNetworkStatus, useThemeController
├── utils/                   # imageUtils, itemCostUtils, itemDeclutter, itemSameness, itemAgeUtils, formatUtils, aiUtils
├── assets/fonts/            # Inter Variable, Merriweather (variable TTF), clover-dot (woff2/woff/ttf)
└── [domain files]           # itemCategory.ts, itemColor.ts, itemSize.ts, itemPresent.ts,
                             # itemPurchaseDate.ts, itemStorageLocation.ts, usageFrequencyInput.ts,
                             # annualUsageFrequency.ts, aiModels.ts, homeItemViewMode.ts, themeMode.ts,
                             # itemOrientation.ts, itemVolumeEstimate.ts, constants.ts, labelConstants.ts

tests/                       # 18+ Playwright e2e specs + tests/utils/ helpers
```

### Routes

| Path | Page component | Feature rendered |
|------|---------------|-----------------|
| `/` | `pages/HomePage` | Navigation hub — links to Inventory, Quests, Skills |
| `/inventory` | `pages/InventoryPage` | `features/home` (item list, search, view modes, camera FAB) |
| `/inventory/capture` | _(none — direct)_ | `features/capture` |
| `/inventory/item/:id` | `pages/ItemPage` | `features/inventory` |
| `/quests` | `pages/QuestsPage` | _(placeholder — future feature)_ |
| `/skills` | `pages/SkillsPage` | _(placeholder — future feature)_ |
| `/settings` | `pages/SettingsPage` | `features/settings` |

### Data flow

1. **Read:** Component → `useLiveQuery` (dexie-react-hooks) or TanStack Query → `itemStore.ts` → Dexie → IndexedDB
2. **Write:** Form submit → `saveItemWithPhoto()` in `itemStore.ts` → Dexie transaction (items + itemPhotos tables)
3. **Capture:** Camera → base64 → `resizeImage()` → `analyzeImage()` (Gemini API) → pending items → user edits → `saveItemWithPhoto()`
4. **Settings/state:** Zustand `useUserStore` persisted to localStorage (secretKey, language, model, viewMode, theme, sort, moneyConversionRate)

### Item structure

All fields are defined in `src/db.ts`. Current DB version: **22**.

| Field | Type | Notes |
|-------|------|-------|
| `id` | `string` | UUID |
| `creationTime` | `number` | Unix ms |
| `lastEditedTime` | `number` | Unix ms |
| `name` | `string` | |
| `description` | `string` | |
| `longDescription` | `string?` | extended AI-generated text; rarely populated |
| `category` | `ItemCategory` | normalized via `normalizeItemCategory()` |
| `tags` | `string[]` | |
| `color` | `string` | normalized via `normalizeItemColor()` |
| `material` | `string` | normalized via `normalizeItemMaterial()` |
| `size` | `ItemSize` | `XS \| S \| M \| L \| XL` |
| `weight` | `number` | kg |
| `orientation` | `ItemOrientation` | `horizontal \| vertical \| diagonal-forward \| diagonal-backward \| neutral` |
| `volumeEstimate` | `ItemVolumeEstimate` | `{ dimensions_cm, compressibility, confidence }` |
| `isPresent` | `boolean` | gift / given away |
| `isDead` | `boolean` | retired from collection (graveyard mode); hidden from normal view |
| `storedIn` | `string` | id of a container item, or `''` |
| `isContainer` | `boolean` | marks item as a selectable storage location |
| `purchasePrice` | `number` | USD |
| `purchaseDate` | `number` | Unix ms, or `UNKNOWN_PURCHASE_DATE_VALUE` (`-1`) |
| `purchaseDateInput` | `PurchaseDateInput` | `'unknown' \| 'approximate' \| 'exact'` |
| `annualUpkeep` | `number` | USD/year |
| `annualUsageFrequency` | `AnnualUsageFrequency` | normalized number (days between uses) |
| `usageFrequencyInput` | `UsageFrequencyInput` | input mode: stable / seasonal / never |
| `thumbnail` | `string?` | 256 px base64; generated at save time, stored on `Item` for list display |
| `detected` | `ItemDetectedFields` | AI snapshot frozen at capture time (see below) |

### AI detection pipeline

**Flow:** camera photo → `analyzeImage()` → Gemini API → `GeminiDetectedItem[]` → `buildPendingItems()` → user edits in `CaptureEditorModal` → `saveAll()` → `saveItemWithPhoto()`

Key files:
- `src/features/capture/services/gemini.ts` — `analyzeImage()`: sends resized photo + prompt, parses JSON response, logs detected items to console in dev mode
- `src/features/capture/services/gemini/prompt.ts` — `buildGeminiPrompt()`: full system prompt with category list, size definitions, field descriptions
- `src/features/capture/services/gemini/schema.ts` — JSON schema passed to Gemini for constrained output
- `src/features/capture/services/gemini/validation.ts` — `normalizeGeminiItem()`: validates and cleans raw API response fields
- `src/features/capture/services/gemini/types.ts` — `GeminiDetectedItem` interface
- `src/features/capture/preview/capturePreviewUtils.ts` — `buildPendingItems()`, `toEditingFormData()`, `getNormalizedFormValues()`
- `src/itemStore.ts` — `createDetectedSnapshot()`: freezes AI values into `item.detected` on save

**AI-detected fields** (Gemini returns these; stored in `item.detected` snapshot):
`name`, `description`, `longDescription`, `category`, `tags`, `color`, `material`, `size`, `weight`, `orientation`

**User-provided only** (not AI-detected, not in `item.detected`):
`purchaseDate`, `purchaseDateInput`, `annualUpkeep`, `annualUsageFrequency`, `usageFrequencyInput`, `storedIn`, `isContainer`, `isPresent`

**Detected snapshot** (`item.detected: ItemDetectedFields`):
- Frozen at first capture; updated only when user re-captures the photo
- Drives drift indicators in `ItemDetail` (highlights fields that differ from the original AI read)
- `ItemDetectedFieldKeys` in `db.ts` controls which fields are tracked — keep it in sync with `createDetectedSnapshot()` in `itemStore.ts`

### Key design patterns

- **Normalize on read and write:** All domain values go through normalize functions (`normalizeItemCategory`, `normalizeAnnualUsageFrequency`, `normalizeStoredIn`, etc.) before storage and after read. `normalizeItemForRead()` in itemStore applies all of them.
- **Detected snapshot:** `item.detected` stores AI-detected values at capture time as `Pick<Item, ItemDetectedFieldKeys>`. Updated only on re-capture, not on user edits. Used to show drift indicators.
- **Thumbnail split:** Full photo in `itemPhotos` table; `item.thumbnail` holds a 256px base64 for list cards. Generated via `resizeImage()` at save time.
- **Field components:** All reusable fields use `onChange(value: string)` — never `onChange(event)`. DOM events are internal to the component.
- **View modes:** `homeItemViewMode` in Zustand: `compact` | `standard` | `dashboard` | `table`.
- **Graveyard mode:** `isGraveyardMode` in `useHomeFiltersStore` (not persisted, resets on reload). When on, only `isDead === true` items are shown; the header switches to an earth-brown theme with a shovel background.

---

## Key Conventions

### Naming

- **Files:** PascalCase for components (`HomeItemCard.tsx`), camelCase for utilities/domain files (`itemCostUtils.ts`, `annualUsageFrequency.ts`)
- **Components:** PascalCase React FC, named export
- **Hooks:** `use` prefix, camelCase
- **Test IDs:** `data-test-id` attribute, kebab-case (`settings-language-select`, `item-name-input`)
- **Constants:** `SCREAMING_SNAKE_CASE` for top-level constants, `PascalCase` for type/union names

### Code style

- TypeScript strict — no `any`, no silenced errors
- `noUnusedLocals` and `noUnusedParameters` are enforced
- Field components: no Zod inside UI components; validation stays in schema files
- Avoid broad refactors while fixing specific issues
- No comments unless the WHY is non-obvious

### Adding a new item field

1. **`src/db.ts`:** Add to `Item` interface + add Dexie migration (bump version, upgrade handler)
2. **`src/itemStore.ts`:** Add to `createDetectedSnapshot()` if AI-detectable; add to `normalizeItem()` with a normalizer
3. **Domain file:** Create `src/item<Field>.ts` with normalize function, constants, type
4. **`src/itemStore.ts`** (`normalizeItem`): call the new normalizer
5. **Form schema:** `src/features/inventory/itemFormSchema.ts` — add field + Zod shape
6. **UI field component:** `src/features/inventory/` — build field with `onChange(value)` API
7. **`ItemEditorForm.tsx`:** Wire into form
8. **`CostUsageSectionFormFields.tsx` or relevant section:** Add to draft type + `buildDraft()` + `draftToUpdates()`
9. **`capturePreviewUtils.ts`:** `src/features/capture/preview/capturePreviewUtils.ts` — add to `getNormalizedFormValues()` and `toEditingFormData()`
10. **`storageTransfer.ts`:** `src/features/settings/storage/storageTransfer.ts` — add to import/export normalization
11. **`homeItemListUtils.ts`:** `src/features/home/itemList/homeItemListUtils.ts` — add to search index if searchable, to sort if sortable
12. **Tests:** Add Playwright coverage if user-facing

### Adding a new settings field

1. `src/store.ts` — add to `useUserStore` state + setter + persist list
2. Wire into `SettingsConfigSection.tsx` (auto-saves on change, no save button)
3. Consume via `useUserStore()` wherever needed

---

## External Dependencies & Integrations

### Gemini API

- **Used for:** Photo recognition (`src/features/capture/services/gemini.ts`)
- **Model:** Configurable, default `gemini-3.1-flash-lite-preview`; options in `src/aiModels.ts`
- **Key storage:** `useUserStore.secretKey` → localStorage only, never leaves browser
- **Cost tracking:** Every request logged to `db['ai-requests']` table with tokens + cents
- **Image limits:** JPEG/PNG/WebP/HEIC, max 20MB, resized to 1024px before upload

### Fonts (local, no CDN)

- Inter Variable: `src/assets/fonts/Inter/Inter-VariableFont_opsz,wght.ttf` → body text (`--font-sans`)
- Merriweather: `src/assets/fonts/Merriweather/Merriweather-VariableFont_opsz,wdth,wght.ttf` → heading fallback (`--font-serif`)
- clover-dot: `src/assets/fonts/clover-dot/font/clover-dot.woff2` → headings (`--font-heading`)

### Storage

No backend, no sync, no auth. All data is local to the browser.

**IndexedDB — `SaccusDB` (Dexie, version 22)**

| Table | Key | Indexes | Contents |
|-------|-----|---------|----------|
| `items` | `id` | `name`, `creationTime` | All item fields (see Item structure above) |
| `itemPhotos` | `itemId` | `updatedAt` | Full-resolution base64 photo per item |
| `ai-requests` | `++id` (auto) | `timestamp`, `type` | Per-request AI usage log (model, tokens, cents) |

**localStorage (Zustand persist)**

| Key | Zustand version | Persisted fields |
|-----|-----------------|-----------------|
| `user-storage` | 3 | `language`, `secretKey`, `recognitionModel`, `homeItemViewMode`, `themeMode`, `homeSortCriterion`, `homeSortDirection`, `moneyConversionRate` |
| `home-filters-storage` | — | `searchQuery` only (`isSearchOpen` and `isGraveyardMode` are ephemeral, reset on reload) |

---

## Current State

### Working

- Full item CRUD (AI capture only — no manual add)
- Photo capture, resize, rotate, crop
- AI recognition via Gemini with cost tracking
- 4 home view modes: compact, standard, dashboard, table
- Advanced search (OR/AND/NOT, `#category`, `@attr`, `-exclusion`)
- Sort by purchase date, price, monthly cost, cost-per-use, weight
- Purchase date modes: Unknown / Approximate (owned-for) / Exact date
- Usage frequency: Never / Stable (slider) / Seasonal (per-month sliders)
- Container/storage location linking
- Declutter scoring algorithm
- Import/export (JSON)
- Graveyard mode: retire items (mark `isDead=true`) without deleting; toggle via shovel button in header
- Dark mode, theme system
- Keyboard navigation on item detail
- Service worker (offline support)
- Playwright e2e suite (18+ specs)
- Custom fonts: Inter Variable, Merriweather, clover-dot

### Settings page order

1. **Language** — language select only, auto-saves
2. **Storage** — import/export, data management
3. **AI** — recognition model, API key, then "Statistics" sublabel + usage stats
4. **Dev Tools** — developer utilities

### Known issues / TODOs

- `GEMINI.md` references OpenAI API (legacy, now uses Gemini exclusively)
- `useCounterStore` in `store.ts` is unused example code
- No WOFF2 for Inter/Merriweather (only TTF served locally)
- No backend; secretKey exposed in localStorage (by design for v1)

---

## Commands

```bash
npm run dev          # Vite dev server on :5173 (HMR)
npm run build        # TypeScript check + Vite build → dist/
npm run lint         # ESLint 9 across src/
npm run preview      # Serve dist/ locally

# E2E tests (requires dev server running or uses auto web-server)
npm run test:e2e                                      # All specs
npm run test:e2e -- tests/home-search.spec.ts         # Single spec
npm run test:e2e -- tests/item-management.spec.ts -g "delete item"  # Single test

# Type check only (no emit)
npx tsc --noEmit
```

---

## What to Always Do / Never Do

### Always

- Run `npx tsc --noEmit` after any TypeScript change
- Run `npm run build` after changes to DB schema, vite config, or broad refactors
- Add Dexie migration (bump version) whenever `Item` interface changes
- Update the full data path for new item fields (db → store → form → capture → import/export → search)
- Use `saveItemWithPhoto()` for all item writes — never write to `db.items` directly from UI
- Use normalize functions from domain files when reading/processing item values
- Use `onChange(value)` not `onChange(event)` in reusable field components
- Add `data-test-id` to new user-visible interactive elements
- Keep photos in `itemPhotos` table; keep `item.thumbnail` for list display

### Never

- Add/Update e2e tests
- Modify files in `src/components/ui/` — wrap instead
- Write Zod schemas inside UI components
- Read or write `db.items` / `db.itemPhotos` directly from components (use `itemStore.ts`)
- Add a backend server or any non-Gemini external service
- Store the secretKey anywhere except localStorage via Zustand
- Use `any` or silence TypeScript errors with `// @ts-ignore`
- Introduce a new state library (Zustand + TanStack Query is the pattern). Stop and ask if required.
- Modify `shadcn/ui` components directly in `src/components/ui/`

### Common mistakes to avoid

- Forgetting `usageFrequencyInput` when adding/migrating items (field exists since DB v14)
- Forgetting `UNKNOWN_PURCHASE_DATE_VALUE = -1` check before date-dependent cost calculations
- Using `annualUsageFrequency === 0` (Never) in cost-per-use — skip those items
- Letting `storedIn === item.id` through (self-reference); `normalizeStoredIn` prevents it
- Skipping `item.detected` update on field additions — `createDetectedSnapshot()` must stay in sync with `ItemDetectedFieldKeys`

## Git Guidelines
- Use clear, descriptive commit messages.
- **Commit Format:** Only include a summary and a detailed description of the work performed.
