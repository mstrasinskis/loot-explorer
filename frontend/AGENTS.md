# AGENTS.md — frontend

Rules for the React app in `frontend/`. The [root AGENTS.md](../AGENTS.md) holds the rules for the whole repository, and this file never repeats them.

## Commands

Run these in `frontend/`.

```bash
npm run dev            # Vite dev server on :5173
npm run dev-host       # same, exposed on the local network (phone camera testing)
npm run dev-https      # same over HTTPS under the Mac's hostname (passkeys and dictation on a phone)
npm run build          # tsc -b + vite build
npx tsc -b             # type check only
npm run lint           # biome check .
npm run format         # biome format --write .
npm run api:types      # regenerate src/api/schema.gen.ts from ../backend/openapi.json
npm run test:e2e -- <spec> -g "<test name>"   # Playwright, Chromium only
npm run screenshots    # the README's pictures into ../docs/screenshots/, on a dev server on :5177
node screenshots/cut-photos.ts   # cut the pictures' sample photos again, after a change of its list
npx --yes knip      # unused files, exports and dependencies, which Biome does not find
```

`knip` reports the unused exports of `src/components/ui/` and of `src/api/schema.gen.ts` too. Those are the libraries' and stay.

Use `npx tsc -b` for type checks. `npx tsc --noEmit` checks nothing here, because `tsconfig.json` is a solution file with `"files": []`.

The dev server proxies `/api` to the backend at `http://127.0.0.1:8000`. `npm run dev-host` and `npm run dev-https` expose that proxy, and with it the backend's OpenRouter credits, to the local network. Use them only on a trusted network.

`npm run dev-https` is the mode `https` of `vite.config.ts`: the dev server over HTTPS on the local network, under the Mac's `.local` name in lower case, or `DEV_HTTPS_HOST`, so that a phone gets the secure context that passkeys, dictation and the location need. It needs mkcert's certificate of that name in `.cert/`, which git ignores, and otherwise fails with the command that makes it. It keeps its port strictly, 5173 or `--port`'s, because the backend's passkey origin names the port. The backend stays on HTTP behind the proxy, with the HTTPS address as `BASE_URL` in its `.env`; [README.md](README.md#https-on-the-local-network) has the setup of the Mac, the phone and the backend. A passkey belongs to the name it was made under, apart from `localhost`'s. For passkeys on `npm run dev`, the backend's `BASE_URL` is `http://localhost:5173`, the dev server's address.

Without Touch ID, passkeys on `npm run dev` work with Chrome DevTools' WebAuthn panel: enable the virtual authenticator environment and add a `ctap2` authenticator on the `internal` transport with *Supports resident keys* and *Supports user verification*.

`npm run build` writes the app to `dist/`, which the backend serves on the API's origin when its `STATIC_DIR` names it, as the image does: its routes get `/index.html`, and every response a `Content-Security-Policy` that lets only the site's own scripts run and connects to the site alone, from `app/frontend.py` ([ADR-0033](../docs/adr/0033-one-image-with-sqlite.md)). The app calls the API by its path, on the page's own origin, and nothing configures another. The dev server sends no policy, so code that needs a new source, such as a font or an image from another origin, needs that policy changed too.

## Stack

- **App:** React 19, React Router 7, TypeScript 6 (strict), Vite 8, Biome 2
- **State and data:**
  - Zustand 5 for persisted settings and this device's sign-in
  - TanStack Query 5 for API reads and writes. The catalog goes through the hooks in `src/item/itemQueries.ts`.
  - No browser database and no service worker: the catalog lives on the backend, TanStack Query caches it in memory only, and the app needs the server. Only the items' pictures stay on the device, in Cache Storage, until they change or the catalog closes ([ADR-0029](../docs/adr/0029-pictures-on-the-device.md)).
- **Forms:** controlled fields on `useState`. There is no form library and no schema library.
- **UI:** shadcn/ui on Radix, Tailwind CSS 4, Lucide, and Onest from `@fontsource/onest` for the headings and figures
- **API types:** openapi-typescript. It declares a peer dependency on TypeScript 5, so `overrides` in `package.json` gives it the project's TypeScript 6. Remove the override once a release accepts TypeScript 6.
- **Tests:** Playwright

## Code map

- `src/App.tsx`, `src/routes.ts`: the routes are
  - `/`: the home page, the assistant chat
  - `/item/:id`: an item, a sheet over the chat on the phone and a panel beside it on the desktop. It is a child route of `/`, rendered through an `Outlet`, so the chat stays mounted and keeps its conversation.
  - `/capture`: photo → AI → review
  - `/settings`
  - `/things`: the catalog page, every item as a photo, with the search, the mark, the category and the order in the query string
  - `/things/:id`: an item over the catalog page, as `/item/:id` is over the chat, a child route of `/things`, so the grid stays mounted with its view
  - `/before-you-buy`: the photo of Before you buy, the things on it that one could buy and the one to think over, or opened without a photo, what the page is for, with the camera
  - `/before-you-buy/sessions/:id`: a Before you buy session, the talk about buying one thing

  A link to an item carries the IDs of the items to page through in `location.state`, made by `itemLocationState()` and read by `readItemIds()` in `routes.ts`. An item opened by its URL has none, so it shows no arrows, and closing it goes to its page, `/` or `/things`. While an item is open, a link to another item replaces its history entry, so that closing the item, which goes back by the router's history index, returns to its page. `ItemPage` serves both item routes, given the item's route and the page it closes to. `AccountGate` renders the start screen instead of the routes while no sign-in is stored, or after the server rejected it.
- `src/pages/`: thin route components.
- `src/features/{assistant,auth,beforeYouBuy,capture,catalog,dictation,inventory,settings}/`: the features. There are no barrels: every import names its file. Each feature has an `AGENTS.md` with its code map: [assistant](src/features/assistant/AGENTS.md), [auth](src/features/auth/AGENTS.md), [beforeYouBuy](src/features/beforeYouBuy/AGENTS.md), [capture](src/features/capture/AGENTS.md), [catalog](src/features/catalog/AGENTS.md), [dictation](src/features/dictation/AGENTS.md), [inventory](src/features/inventory/AGENTS.md) and [settings](src/features/settings/AGENTS.md).
- [src/components/AGENTS.md](src/components/AGENTS.md): the app shell, the form fields and the shadcn primitives, with the rules of the components
- [src/item/AGENTS.md](src/item/AGENTS.md): the item that every feature reads: its types, its lists, its drafts, its API, its pictures on the device and its queries
- [src/api/AGENTS.md](src/api/AGENTS.md): the client of the backend API, its errors and the query client
- `src/store.ts`: `useUserStore`, persisted as `user-storage` (v16): `signInSecret`, the secret of this device's sign-in, which the password, a passkey or a new catalog opened and every request carries, the theme, Auto, Light or Dark, and `showAiCosts`, whether the app shows what each billed request cost, on by default, and no more. It has no `partialize`, so all state is persisted, `signInSecret` included. A state older than v16 keeps its theme and its costs' setting, and loses the account token or the sign-in it held.
- `public/theme.js` and `src/theme.ts`: the theme. The script, loaded in the head of `index.html`, reads the stored choice and sets the `dark` class, `color-scheme` and the `theme-color` meta before the first paint, following the system's scheme for Auto; it is a file because the site's policy admits no inline script, and it reads the store's key and field, which `tests/theme.spec.ts` guards. `followTheme()` in `src/theme.ts`, called by `main.tsx`, applies a later change of the choice, or of the system's scheme in Auto, the same way.
- `src/utils/imageUtils.ts`: resize, rotate and crop, and data URL conversion. `src/utils/photoErrors.ts`: `isAboutPhoto()`, whether an error is an answer about the photo itself, such as `sensitive_content`, after which neither the capture nor Before you buy offers *Try again*, so that such a photo is retaken rather than sent again; both read the API's error as the cause of the error they throw. `src/utils/formatUtils.ts`: `things()`, a number of things as the person reads it, "1 thing" or "5 things", and the token counts.

For anything not listed here, read the code rather than old notes.

## Data rules

- **No direct API calls for the catalog from UI code.** Components read the catalog through the query hooks in `itemQueries.ts` and write through its mutation hooks, which call `itemApi.ts`. A write anywhere else would leave the screens showing stale data.
- Every item write goes through `saveItemWithPhoto()`:
  - It sends the item with `PUT /api/items/{id}`, and a photo with `PUT /api/items/{id}/photo`. The server validates the item and makes the 256 px thumbnail.
  - An empty photo leaves the stored photo alone, and the save hook sends none when the photo equals the stored one, which the item dialog passes.
  - A new item is written before its photo. A stored item gets its photo first, so that a failed upload leaves the item as it was.
- **Photos:** an item carries its `photoVersion`, not its pictures. The thumbnail comes from `GET /api/items/{id}/thumbnail`, through `StoredItemThumbnail` in `features/inventory/` or the catalog's tile, and only the item dialog loads the full photo, from `GET /api/items/{id}/photo`; each is a data URL, kept on the device by its version. When you change photo behavior, check both paths.
- **Failures:** a failed load shows `LoadError` with a retry button, and so does the chat's failed send. A failed save or delete shows an alert and stays on the screen, so the user's input is not lost.
- **Canvas work:** use `imageUtils.ts`. Never duplicate canvas logic in components.
- **No normalization on read:** the API validates every item it stores, so the app takes its fields as they are. The editor's `itemDraft.ts` parses its inputs with the domain helpers, such as `normalizeAnnualUpkeep` and `normalizeDaysBetweenUses`, and sends only values that the API accepts: the API's rules are in `../backend/app/catalog/fields.py`.
- **Versioned persistence:** changing persisted settings needs a `useUserStore` version bump with a migration. `Item` changes go through the backend, whose checklist is in [backend/app/catalog/AGENTS.md](../backend/app/catalog/AGENTS.md).
- **Pitfalls:**
  - `purchaseDate === UNKNOWN_PURCHASE_DATE_VALUE` (`-1`) means the date is unknown. Check for it before any date math.
  - `daysBetweenUses === 0` means the item is never used. Skip such items in cost-per-use.
  - `storedIn` must never equal the item's own ID.

**Adding or changing an item field** means updating the whole path, in this order:

1. `itemTypes.ts` in `src/item/`: the field, in `ItemFields`
2. the field's file beside it
3. `itemDraft.ts` and `ItemEditDialog.tsx` in `features/inventory/`, and a field component if the field needs one
4. the backend, which stores the items: its checklist is in [backend/app/catalog/AGENTS.md](../backend/app/catalog/AGENTS.md)

## UI rules

- **The app's style is Heather and Mist,** Heath for short ([style guide](../docs/style-guide.md), [ADR-0020](../docs/adr/0020-heather-and-mist.md)). Every UI change follows the guide: Tailwind's classes and the tokens' in the components, no stylesheet rules of its own, a look checked in the light and the dark theme, and the guide's [checks](../docs/style-guide.md#checks) printing nothing over `src/`.
- Give every new user-visible interactive element a stable kebab-case `data-test-id`.

## Tests

- **Do not add or update Playwright specs unless the task asks for them.**
- [tests/AGENTS.md](tests/AGENTS.md) holds the rules of writing a spec and what each spec covers, and [screenshots/AGENTS.md](screenshots/AGENTS.md) the README's pictures.

## API rules

- The API types come only from `src/api/schema.gen.ts`. When `../backend/openapi.json` changes, run `npm run api:types` and commit the regenerated file with the change.
- The generated file is committed, so a copy of `frontend/` builds without `backend/`.
- Every module that sends requests is a `*Api.ts` file: `src/item/itemApi.ts` for the item API, and `features/<feature>/<name>Api.ts` for a feature's own calls, `accountApi.ts`, `assistantApi.ts`, `profileApi.ts`, `recognitionApi.ts`, `usageApi.ts`, `functionsApi.ts`, `beforeYouBuyApi.ts`, `transcriptionApi.ts`, `passkeysApi.ts`, `catalogArchiveApi.ts` and `versionApi.ts`. They send through `apiRequest()`, `apiRequestBlob()` or `apiRequestEvents()` in `src/api/client.ts`, never through `fetch`. Components call their functions and hooks, never `apiRequest()` itself.
- The frontend owns every user-facing error text and picks it by the error `code`. Never show the API's `message` or `details`, which are for developers. A feature gives `userMessage()` the texts of the codes that mean something to it and one fallback for the rest. `ERROR_CODES` in `errors.ts` lists every code, so a new backend code fails `tsc` there.
- The frontend calls only our API. Biome's `noRestrictedImports` rule rejects `@supabase/**` imports, a database provider's SDK.

## Code rules

- Do not use `any` or `@ts-ignore`. Fix the underlying cause.
- Do not add another state library beyond Zustand and TanStack Query without asking first.
- **Naming:**
  - PascalCase for component files
  - camelCase for utility and domain files
  - a `use` prefix for hooks
  - SCREAMING_SNAKE_CASE for top-level constants
