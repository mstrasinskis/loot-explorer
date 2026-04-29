# Project Rules

## App Architecture

- This is a Vite + React + TypeScript app. Prefer existing React patterns, hooks, and component structure over introducing new frameworks or state libraries.
- Keep IndexedDB access behind `src/db.ts` and `src/itemStore.ts`. Use existing store helpers and normalization functions instead of reading or mutating Dexie tables directly from UI components.
- When adding or changing item fields, update the full data path: `src/db.ts`, `src/itemStore.ts`, relevant normalization helpers, form schema/types, storage import/export, UI, and Playwright fixtures/tests.
- Treat persisted data as versioned. Add Dexie migrations when schema changes require existing local databases to be upgraded safely.

## UI And Product Behavior

- Preserve the existing visual language.
- Add stable `data-test-id` attributes for user-visible workflows that need Playwright coverage.

## Images And Photos

- Use `src/utils/imageUtils.ts` for resize, rotate, and crop behavior. Do not duplicate canvas image logic in components.
- Store full item photos in `itemPhotos` and thumbnails on item records through `saveItemWithPhoto`; keep home cards using thumbnails and detail views using full photos.
- When changing photo behavior, verify thumbnail regeneration and the full-photo detail path.

## Tests And Verification

- Run `npm run build` after TypeScript or build-affecting changes.
- Run targeted Playwright tests for changed workflows with `npm run test:e2e -- <spec> -g "<test name>"`.
- Broaden to related specs when touching shared editor, storage, routing, image, or IndexedDB behavior.
- Keep Playwright tests user-oriented: interact through visible controls and `data-test-id` hooks rather than implementation details.
- Use helpers under `tests/utils/` for item creation, IndexedDB setup, and photo assertions instead of duplicating test setup.

## Code Quality

- Keep edits scoped to the user request. Avoid broad refactors while changing a specific workflow.
- Prefer domain helpers such as `normalizeAnnualUsageFrequency`, `normalizeItemOwner`, `normalizeStoredIn`, and cost/date utilities over inline normalization.
- Keep files TypeScript-strict and lint-friendly; do not silence errors without addressing the underlying issue.

# UI field architecture

When working on form fields or form refactors in this repository:

- Reusable field components must use controlled value-based APIs.
- Do not expose HTMLElement, HTMLInputElement, HTMLSelectElement, or DOM event types in public reusable field props.
- Do not use `onChange(event)` as the public contract. Use `onChange(value)`.
- Keep DOM refs and DOM event handling internal to web-specific component implementations.
- Do not embed Zod schemas inside UI components.
- UI field components may receive validation presentation state such as `invalid` and `errorMessage`, but validation logic and schemas must stay outside the visual components.
- For typed fields such as money/number inputs, keep parsing and formatting separate from the external typed value contract.
- Prefer consistent prop naming across all field components.
- Prefer pragmatic refactors over heavy abstraction.


## UI foundation

- shadcn/ui is the default foundation for reusable UI primitives in this repository.
- Prefer shadcn/ui over bespoke styled primitive components.
- Preserve semantic app-specific components, but build them on top of shadcn/ui where practical.
- Avoid duplicated custom styling and duplicated primitive interaction logic.
- Keep business logic and validation logic outside visual primitives.
- Keep migrations incremental and reviewable.

# Rules

- Do not change shadcn compnents `./src/components/ui`. When changes required, create a wrapper and apply changes there.
