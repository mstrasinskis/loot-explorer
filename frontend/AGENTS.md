# AGENTS.md — frontend

Rules for the React app in `frontend/`. The [root AGENTS.md](../AGENTS.md) holds the rules for the whole repository, and this file never repeats them.

## Commands

Run these in `frontend/`.

```bash
npm run dev            # Vite dev server on :5173
npm run dev-https      # same over HTTPS under the Mac's hostname, exposed on the local network (a phone)
npm run build          # tsc -b + vite build
npx tsc -b             # type check only
npm run lint           # biome check .
npm run format         # biome format --write .
npm run api:types      # regenerate src/api/schema.gen.ts from ../backend/openapi.json
npm run test:e2e -- <spec> -g "<test name>"   # Playwright, API mocked: Desktop Chrome and WebKit on a phone; --project=chromium or phone for one
npm run test:built     # the built dist/ on the real backend on :8011, after npm run build
npm run screenshots    # the README's pictures into ../docs/screenshots/, on a dev server on :5177
node screenshots/cut-photos.ts   # cut the pictures' sample photos again, after a change of its list
npx --yes knip      # unused files, exports and dependencies, which Biome does not find
```

`knip` also reports the unused exports of `src/components/ui/` and `src/api/schema.gen.ts`. Those are the libraries' and stay.

Use `npx tsc -b` for type checks. `npx tsc --noEmit` checks nothing here, because `tsconfig.json` is a solution file with `"files": []`.

The dev server proxies `/api` to the backend at `http://127.0.0.1:8000`, which it reaches under that address, and answers only `localhost`, the names under `.localhost`, IP addresses and the name of `npm run dev-https`, so that a page that rebinds its DNS to this machine reaches neither. `npm run dev-https` exposes that proxy, and with it the backend's OpenRouter credits, to the local network. Use it only on a trusted network.

`npm run dev-https` serves over HTTPS under the Mac's `.local` name, or `DEV_HTTPS_HOST`, so that a phone gets the secure context that passkeys, dictation and the location need: on plain HTTP at a network address, the start screen offers no way in. It needs mkcert's certificate of that name in `.cert/`, which git ignores, and keeps its port strictly, because the backend's passkey origin names the port. The backend stays on HTTP behind the proxy, with the HTTPS address as its `BASE_URL`: [README.md](README.md#https-on-the-local-network) has the setup. Passkeys made under the `.local` name are not `localhost`'s. On `npm run dev`, the backend's `BASE_URL` is `http://localhost:5173`, or no passkey signs in.

Without Touch ID, passkeys on `npm run dev` work with Chrome DevTools' WebAuthn panel: enable the virtual authenticator environment and add a `ctap2` authenticator on the `internal` transport with *Supports resident keys* and *Supports user verification*.

`npm run build` writes `dist/`, which the backend serves when `STATIC_DIR` names it, as in the image ([ADR-0033](../docs/adr/0033-one-image-with-sqlite.md)), with a Content Security Policy from its `app/frontend.py` that runs only the site's own scripts and connects to the site alone. The dev server sends no policy, so code that needs a new source, such as a font or an image from another origin, needs that policy changed too. `npm run test:built` runs the build under it.

## Stack

- **App:** React 19, React Router 7, TypeScript 6 (strict), Vite 8, Biome 2
- **State and data:** Zustand 5 for the persisted settings and this device's sign-in, and TanStack Query 5 for API reads and writes.
  - No browser database and no service worker: the catalog lives on the backend, TanStack Query caches it in memory only, and the app needs the server. Only the items' pictures stay on the device, in the browser's HTTP cache ([ADR-0029](../docs/adr/0029-pictures-on-the-device.md)), which a sign-out's answer empties.
- **Forms:** controlled fields on `useState`, with no form library and no schema library.
- **UI:** shadcn/ui on Radix, Tailwind CSS 4, Lucide, and Onest from `@fontsource/onest` for the headings and figures
- **API types:** openapi-typescript. Its peer dependency on TypeScript 5 is overridden in `package.json`. Remove the override once a release accepts TypeScript 6.
- **Tests:** Playwright

## Code map

- `src/App.tsx`, `src/routes.ts`: the routes are
  - `/`: the home page, the assistant chat
  - `/item/:id`: an item, a child route of `/`, so the chat stays mounted and keeps its conversation
  - `/capture`: photo → AI → review
  - `/settings`
  - `/things`: the catalog page, with its search, mark, category and order in the query string
  - `/things/:id`: an item, a child route of `/things`, so the grid keeps its view
  - `/before-you-buy` and `/before-you-buy/sessions/:id`: Before you buy's photo, and a session

  A link to an item carries the IDs to page through in `location.state` (`itemLocationState()`, `readItemIds()`), and *Ask about it* the item's name for the chat (`askAboutState()`, `readAskAbout()`). An item opened by its URL has none, and closes to its page. Otherwise closing goes back one history entry, so a link to another item while one is open replaces its entry. `ItemPage` serves both item routes. `AccountGate` shows the start screen in place of the routes while no sign-in is stored, once it has expired, or after the server rejected it.
- `src/pages/`: thin route components.
- `src/features/{assistant,auth,beforeYouBuy,capture,catalog,dictation,inventory,settings}/`: the features. There are no barrels: every import names its file. Each feature has an `AGENTS.md` with its code map: [assistant](src/features/assistant/AGENTS.md), [auth](src/features/auth/AGENTS.md), [beforeYouBuy](src/features/beforeYouBuy/AGENTS.md), [capture](src/features/capture/AGENTS.md), [catalog](src/features/catalog/AGENTS.md), [dictation](src/features/dictation/AGENTS.md), [inventory](src/features/inventory/AGENTS.md) and [settings](src/features/settings/AGENTS.md).
- [src/components/AGENTS.md](src/components/AGENTS.md): the app shell, the form fields and the shadcn primitives, with the rules of the components
- [src/item/AGENTS.md](src/item/AGENTS.md): the item that every feature reads: its types, its lists, its drafts, its API, the addresses of its pictures and its queries
- [src/api/AGENTS.md](src/api/AGENTS.md): the client of the backend API, its errors and the query client
- `src/store.ts`: `useUserStore`, persisted as `user-storage`: this device's sign-in, a local ID and its expiry, the theme and `showAiCosts`, whether the app shows what each billed request cost. It has no `partialize`, so all of it is persisted. It never holds the sign-in's secret, which only the server's HttpOnly cookie `loot_sign_in` carries. The migration to v17 drops the secret that earlier versions stored, so such a device signs in once more, and deletes their Cache Storage of the pictures, `loot-explorer-pictures`, once.
- `public/theme.js` and `src/theme.ts`: the theme. The script applies the stored choice before the first paint. It is a file because the site's policy admits no inline script, and it reads the store's key and field, which `tests/theme.spec.ts` guards. `followTheme()` in `src/theme.ts` applies later changes the same way.
- `src/utils/imageUtils.ts`: resize, rotate, crop and data URL conversion, and an item's box within its crop, turned with the crop, for the background blur. A crop draws only its square, of at most 1024 pixels, and `cropImages()` cuts several from one decode of the photo, one at a time: a canvas the size of a phone's photo for each thing at once took the page past Safari's memory.
- `src/utils/photoErrors.ts`: `isAboutPhoto()`, whether an error is an answer about the photo itself, such as `sensitive_content`. After one, neither the capture nor Before you buy offers *Try again*, so that the photo is retaken rather than sent again. Both pass it the API's error, the `cause` of the error they throw.
- `src/utils/formatUtils.ts`: `things()`, a count of things as the person reads it, and the token counts.

For anything not listed here, read the code rather than old notes.

## Data rules

- **No direct API calls for the catalog from UI code.** Components read the catalog through the query hooks in `itemQueries.ts` and write through its mutation hooks, which call `itemApi.ts`. A write anywhere else would leave the screens showing stale data.
- Every item write goes through `saveItemWithPhoto()`. The server validates the item and makes the thumbnail.
  - An empty photo leaves the stored photo alone, and the save hook sends none when the photo equals the stored one.
  - A new item is written before its photo. A stored item gets its photo first, so that a failed upload leaves the item as it was.
- **Photos:** an item carries its `photoVersion`, not its pictures. The thumbnail comes from `GET /api/items/{id}/thumbnail`, through `StoredItemThumbnail` or the catalog's tile, and only the item dialog loads the full photo, from `GET /api/items/{id}/photo`. Each is a plain `<img>` of its address with the version, `?v=`, from `itemPictureUrl()` in `src/item/itemApi.ts`, which the browser loads with the sign-in's cookie and keeps in its HTTP cache. A new photo has a new address. When you change photo behavior, check both paths.
  - The original of a blurred photo, named by `originalPhotoVersion`, is no `<img>`: only the photo's editor reads it, through `useOriginalPhoto()`, because its route asks for the client header. The blur's buttons show only where `useBackgroundBlurOffered()` says that the instance offers it ([ADR-0044](../docs/adr/0044-background-blur-by-a-model-in-the-image.md)).
- **Failures:** a failed load shows `LoadError` with a retry button, and so does the chat's failed send. A failed save or delete shows an alert and stays on the screen, so the user's input is not lost.
- **Canvas work:** use `imageUtils.ts`. Never duplicate canvas logic in components.
- **No normalization on read:** the API validates every item it stores, so the app takes its fields as they are. The editor's `itemDraft.ts` parses its inputs with the domain helpers, such as `normalizeAnnualUpkeep` and `normalizeDaysBetweenUses`, and sends only values that the API accepts. The API's rules are in `../backend/app/catalog/fields.py`.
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
- Every module that sends requests is a `*Api.ts` file: `src/item/itemApi.ts` for the item API, and `features/<feature>/<name>Api.ts` for a feature's own calls. They send through `apiRequest()`, `apiRequestBlob()` or `apiRequestEvents()` in `src/api/client.ts`, never through `fetch`. Components call their functions and hooks, never `apiRequest()` itself.
- What the browser loads by its address goes without a request of ours: the pictures, as an `<img>`, and *Export catalog*, as a link with `download`, so that the browser streams it to the disk. Each takes its address from its `*Api.ts` file, and the browser sends the sign-in's cookie with it. Those routes are GETs that change nothing, so the server asks them for no client header.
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
