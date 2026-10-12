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
npx --yes knip      # unused files, exports and dependencies, which Biome does not find
```

`knip` reports the unused exports of `src/components/ui/` and of `src/api/schema.gen.ts` too. Those are the libraries' and stay.

Use `npx tsc -b` for type checks. `npx tsc --noEmit` checks nothing here, because `tsconfig.json` is a solution file with `"files": []`.

The dev server proxies `/api` to the backend at `http://127.0.0.1:8000`. `npm run dev-host` exposes that proxy, and with it the backend's OpenRouter credits, to the local network. Use it only on a trusted network.

`VITE_API_BASE_URL` in `.env` points the app at a backend on another origin instead. See `.env.example`.

The Blueprint `../render.yaml` builds the app for Render the same way, `npm ci --include=dev && npm run build` on a pinned Node, and publishes `dist/` as a static site, with `VITE_API_BASE_URL` set in Render's dashboard and never in the repository. Every path is rewritten to `/index.html`, and the files are served before the rewrite. The site sends a `Content-Security-Policy` from `render.yaml`: scripts only from the site itself, styles from it and inline, images from it and data URLs, and connections only to it and the backend. A new source, such as a font or an image from another origin, needs a change there. Check such a change in a production build, because the dev server sends no policy.

## Stack

- **App:** React 19, React Router 7, TypeScript 6 (strict), Vite 8, Biome 2
- **State and data:**
  - Zustand 5 for persisted settings and the account token
  - TanStack Query 5 for API reads and writes. The catalog goes through the hooks in `src/item/itemQueries.ts`.
  - No browser database and no service worker: the catalog lives on the backend, TanStack Query caches it in memory only, and the app needs the server.
- **Forms:** controlled fields on `useState`. There is no form library and no schema library.
- **UI:** shadcn/ui on Radix, Tailwind CSS 4, Lucide, and Onest from `@fontsource/onest` for the headings and figures
- **API types:** openapi-typescript. It declares a peer dependency on TypeScript 5, so `overrides` in `package.json` gives it the project's TypeScript 6. Remove the override once a release accepts TypeScript 6.
- **Tests:** Playwright

## Code map

- `src/App.tsx`, `src/routes.ts`: the routes are
  - `/`: the home page, the active decluttering trials above the assistant chat
  - `/item/:id`: an item, a sheet over the chat on the phone and a panel beside it on the desktop. It is a child route of `/`, rendered through an `Outlet`, so the chat stays mounted and keeps its conversation.
  - `/trial/:id`: the end of a decluttering trial, over the chat, a child route of `/` as the item is
  - `/capture`: photo → AI → review
  - `/settings`
  - `/decluttering`: decluttering, a column with the latest groups, the trials, the sessions and the button that runs a new analysis, and beside it on the desktop the page's intro, or the group whose session starts
  - `/decluttering/sessions/:id`: a decluttering session, the chat on one group, beside the group. It is a child route of `/decluttering`, rendered through an `Outlet`, so the column stays mounted beside it on the desktop; the phone shows the session alone, with a back link to the column.

  A link to an item carries the IDs of the items to page through in `location.state`, made by `itemLocationState()` and read by `readItemIds()` in `routes.ts`. An item opened by its URL has none, so it shows no arrows, and closing it goes to `/`. While an item is open, a link to another item replaces its history entry, so that closing the item, which goes back by the router's history index, returns to the chat. No route lists the whole catalog. `AccountGate` renders the start screen instead of the routes while no token is stored, or after the server rejected it.
- `src/pages/`: thin route components.
- `src/features/{account,assistant,capture,decluttering,inventory,settings}/`: the features. There are no barrels: every import names its file.
  - `account/`: the start screen, which creates a catalog or opens one by its token, `AccountGate`, `TokenField`, `useAccount()` and `deleteAccount()`. A creation that the server refuses with `invalid_signup_password` makes the start screen ask for the server's sign-up password, and sends it, trimmed, with the next try. A server without one never asks.
  - `capture/`: `CaptureButton`, the camera at the left of the chat's composer, an icon on the phone and the pill *Add from a photo* on the desktop, which takes the photo and opens the capture review with it, and the review itself: the photo with a marker on each recognized item, which scrolls to its row; *Needs a look* for the items that the catalog may hold already, whose two answers set the item's keep; a row per item, `PendingItemRow`, with its photo's editor, its editor and its keep switch; and `CaptureFootBar`, *Cancel* and *Keep N things*, sticky on the phone. The review asks `POST /api/items/duplicates` which stored items the pending ones may be, and never while it saves, because each save refreshes the item queries. Saving or cancelling returns to the chat.
  - `assistant/`: the chat on `/`. `AssistantChat` keeps the conversation in component state, lost on a reload, and sends the last 20 messages of it, the backend's cap, with each message through `assistantApi.ts`, with the date of today where the person is, from `localDate()`, and with the person's location once they have shared it in the conversation; the texts for the error codes go through `userMessage()`, as `recognitionApi.ts`'s do. While a request runs, the chat lists its steps above the progress line, the tool calls that `sendMessages()` reports from the stream as each ends, each a `ToolCallLine`, the line of an answer's tool-call list. When an answer says `needsLocation`, the chat offers a button that asks the browser for the location through `geolocation.ts`, which rounds it to two decimals, keeps it for the rest of the conversation and sends the turn "Use my location" with it; when the browser refuses, or has no Geolocation API, because the page is not a secure context, a notice names the two ways out, allowing location access or naming a place, and nothing is sent. When an answer says `offersDecluttering`, the chat offers the button *Find excess among these N items*, which runs `POST /api/decluttering/analysis` on the answer's items through `useRunAnalysis()` in `declutteringApi.ts`, with its pending line and its error under the button, and opens the decluttering page when the run is done; the chat waits for the run. The turns stack from the foot of the screen up, over `Composer`, and the chat's purpose stands there before the first question. `AssistantMessage` shows a turn: the person's message as a bubble, and an answer's reply as plain text, its question, the cited items as photos that open the item dialog, each link carrying the answer's item IDs so that the dialog pages through them, with the thumbnails from `useAllItems()`, the sources, and a footer line: the credit to Open-Meteo under an answer whose weather call succeeded, and the tool calls in a collapsible list, whose summary gives the answer's price, its `usage`, after the count; an answer without tool calls shows the price alone.
  - `inventory/`: `ItemDialog`, the item, with its arrows, its position such as "1 of 2", and its close button, around `ItemDetail`, the item's photo, figures, notes and actions. On the phone it is a modal bottom sheet over the chat; on the desktop, as wide as Tailwind's `lg`, which `useIsDesktop()` in `src/hooks/` tells, it is a panel beside the chat, not modal, which takes the focus when it opens and closes with Escape, and the chat stays usable, its open item's photo marked with `aria-current`. `ItemEditDialog` is the one editor of an item's fields, which the item dialog and the capture review's rows open. `itemDraft.ts` turns an item into the editor's draft, and the draft back into the fields that the API accepts, with the note drafts of `src/item/noteDraft.ts`, which the editor shows in a `TextListField` up to `MAX_ITEM_NOTES`.
  - `decluttering/`: the page at `/decluttering`, which the header's menu opens. `Decluttering` is the page's layout: a column with the groups of the latest analysis, from `GET /api/decluttering/analysis` through `useAnalysis()` in `declutteringApi.ts`, which maps the 404 before the first run to null, then `DeclutteringTrials`, `DeclutteringSessions`, and the analysis's line with the button that runs a new one with `POST /api/decluttering/analysis` through `useRunAnalysis()`, which takes the IDs of the items to look at, or null for the whole catalog, which the page's button sends, and puts the answer, without its usage, in the query's cache; beside the column, on the desktop, the session's route through an `Outlet`, the group whose session starts, or the page's intro. The analysis's line says what the run covered, the whole catalog or the items chosen in the chat, and after a run on chosen items the button reads *Look at the whole catalog*. Its texts for the error codes go through `userMessage()`. Opening a group opens the session that is open on it, matched by `isSameGroup()` because a session keeps a copy of its group, or else starts one with `POST /api/decluttering/sessions` through `useStartSession()` in `sessionsApi.ts` and opens its page once it is ready. A start is a billed call of up to two minutes, so only the person's opening of a group makes one; while it runs, the page's buttons wait, and its pending line and its error stand in the session's place on the desktop and under the group's row on the phone. `groups.ts` holds `isSameGroup()` and `useCatalog()`, the catalog by item ID from `useAllItems()`, for the names and thumbnails of the groups' items. `DeclutteringGroupDetail` shows a group beside its session, or above it on the phone: its title, its why, its purposes as badges, an inferred one outlined with a question mark, and its items as rows with their use and cost per use, which open the item dialog, each link carrying the group's item IDs. An item deleted since the analysis is left out. `DeclutteringTrials` lists the active trials in the column, from `useTrials()` in `trialsApi.ts`, each with the day it has reached, as links to the end of the trial, or nothing while there is none. `DeclutteringSessions` lists the sessions in the column, from `GET /api/decluttering/sessions` through `useSessions()`, the open ones first and the one on the screen marked, or nothing while there is none. `DeclutteringSession`, the page at `/decluttering/sessions/:id`, shows the session from `useSession()` in its group's detail: the thread, in which the opening message is left out because the app sent it, *Close session*, through `useCloseSession()`, and the `Composer`, which sends the message with `POST …/messages` through `useSendMessage()`, whose turn joins the session in the query's cache. `DeclutteringTurnCard` shows a turn of the agent: its reply, the candidates as cards, each with its why, what the person loses and gains, its substitutes, the purchase and what is unknown, and on the latest turn of an open session the trial's length, 14, 30 or 90 days, as a `SegmentedControl`, with *Live without it*, which sends "Try living without {name} for {n} days." as the person's message; then the question, the notes the agent saved and the trials it started. After a turn, the hooks read again what its tools wrote: the item queries for a note on an item, the profile with `invalidateProfile()` for a note about the person, and the trials with `invalidateTrials()` for a trial. The texts for the error codes go through `userMessage()`. `TrialCards` sits above the chat on the home page and shows the active trials as rows, from `GET /api/decluttering/trials` through `useTrials()` in `trialsApi.ts`, or nothing while there is none. `TrialCard` is one trial's row: "Needed it" takes what for, inline, and sends it to `…/needed`, and "Finish" opens `TrialEnd`, the end of the trial at `/trial/:id`, full screen on the phone and a dialog on the desktop, which finds its trial in `useTrials()`: "Let it go" ends the trial with part and "Bring it back" with keep, through `…/end`, and "Extend…" opens a date input, between tomorrow and a year ahead by the local date, for `…/extend`; each closes the screen. Once the last day has come, the row says how many days the trial ran, and "How did it go" opens the screen in place of "Needed it" and "Finish". Each action's hook puts the answer in the trials' cache and reads the list again, and the need refetches the item queries with `invalidateItems()`, because the API wrote a note on the item. A trial starts in a decluttering session, never in the UI.
  - `settings/`: the sections of `/settings`, in one column on the phone, and on the desktop with About you in a column of its own on the right. The Account section shows the token, the day the catalog was created and how many things it holds, signs out, and deletes the catalog with `DELETE /api/accounts/me` after a confirmation that names how many things go. Both leave through `signOut()`. The About you section edits the notes about the person, from `GET /api/profile` through `useProfile()` in `profileApi.ts`, as the rows of a `TextListField` up to `MAX_PROFILE_NOTES`, a note that decluttering saved marked *From decluttering* while its text stays, and saves them with `PUT /api/profile` through `useSaveProfile()`, which puts the answer in the query's cache. The form starts from the notes as loaded and from the saved ones after each save, so a refetch in between loses nothing typed, and a failed save shows an alert. The Currency section holds the exchange rate from US dollars, and AI use shows the totals of `useUsage()` as a statistics grid.
- `src/components/app/`: the app shell. `AppHeader` holds `Logo`, the mark and the wordmark, followed on the desktop by the page's name, and the ⋮ menu with *Declutter*, the Theme row, whose segments Auto, Light and Dark are radio items of the menu and keep it open, and *Settings*, the current page's item checked; on the phone, an inner page shows `BackLinkButton` and its title in the logo's place, or with `phoneTitle` a title over a line of detail, as a decluttering session names its group. `ContentSection` is a titled section of a page or a dialog, `Composer` the pill at the foot of a chat, whose text grows with its lines, `AppDialog` the alert and the confirmation of `useAppDialog()`, and `LoadError` the failed-load message with its *Try again* button. `src/components/fields/`: reusable form fields, among them `TextListField`, a list of texts with a remove button each and an add button up to a limit, as text fields in a form, such as the item's editor, or with `variant="rows"` as the rows of a list between hairlines, edited in place, each with an optional line under it, as the notes about the person in Settings. Its rows have stable keys, so that a row keeps its input when the rows before it go. `src/components/ui/`: the shadcn primitives that the app renders. One that nothing renders is deleted, and `npx shadcn add` brings it back.
- `src/item/`: the item, which every feature reads.
  - `itemTypes.ts`: the types `ItemFields`, what the app sends, `ItemToSave`, the fields with the ID that the client makes, and `Item`, a stored item with what the server set.
  - `itemCategory.ts` and `itemColor.ts`: the two closed lists. Each takes its union from `schema.gen.ts` and keeps one record keyed by it, the category labels and the color swatches, so a value the backend adds fails `tsc` until it has its row there. `ITEM_CATEGORIES` and `ITEM_COLORS`, the pickers' orders, are the records' keys. The category icons, in `features/inventory/categoryIcons.ts`, are keyed the same way.
  - `note.ts`: `Note`, a note as the app saves it, which is the API's input shape, an item's or the person's, `MAX_ITEM_NOTES`, and `noteKey()`, a note's identity within its list, its text and its related item. `noteDraft.ts`: `NoteDraft`, a note in an editor, `newNoteDraft()`, `buildNoteDrafts()` and `applyNoteDrafts()`, which turns the drafts back into notes: a note whose text stayed is sent as it was, a new or changed text as the user's, and blank and repeated notes are left out.
  - `itemPurchaseDate.ts` and `daysBetweenUses.ts`: the other fields' constants and the helpers that the forms parse their inputs with.
  - `itemApi.ts`: every request to the item API: the reads, `saveItemWithPhoto()`, `deleteItem()`, and `findDuplicates()`, for `POST /api/items/duplicates`.
  - `itemQueries.ts`: the TanStack Query hooks over `itemApi.ts`.
    - Every item query key starts with the `items` prefix, and the mutation hooks invalidate it.
      - A successful delete leaves out the deleted item's own queries. Its dialog is still open, and their refetch would get 404.
    - The duplicate check is a billed model call, so it sets `staleTime: Infinity`. Only a catalog write or a retry asks again.
    - The full photos have keys of their own, outside that prefix, so that saving an item's fields does not download its photo again. The save hook updates that cache after an upload.
- `src/store.ts`: `useUserStore`, persisted as `user-storage` (v12): the token, the currency rate and the theme, Auto, Light or Dark, and no more. It has no `partialize`, so all state is persisted, `accountToken` included.
- `public/theme.js` and `src/theme.ts`: the theme. The script, loaded in the head of `index.html`, reads the stored choice and sets the `dark` class, `color-scheme` and the `theme-color` meta before the first paint, following the system's scheme for Auto; it is a file because the site's policy admits no inline script, and it reads the store's key and field, which `tests/theme.spec.ts` guards. `followTheme()` in `src/theme.ts`, called by `main.tsx`, applies a later change of the choice, or of the system's scheme in Auto, the same way.
- `src/features/capture/recognitionApi.ts`: `analyzeImage()`, which sends `POST /api/recognize` through `apiRequest()` and gives a failure its text through `userMessage()`, with texts of its own for the codes about the photo. The backend records the usage of each billed request, and `useUsage()` in `src/features/settings/usageApi.ts` reads it from `GET /api/usage`.
- `src/api/`: the backend API.
  - `client.ts`: `apiRequest()`, which adds `X-Requested-With` and the stored token to every request and returns the JSON body, `apiRequestBlob()`, which returns the body as a blob, such as a photo, and `apiRequestEvents()`, which reads a stream of server-sent events, calls back with each event before the last, and returns the last; an `error` event, or a stream that ends before its last event, throws `ApiRequestError`. An error response throws `ApiRequestError`, and a missing response `ServerUnreachableError`, each logged there once, with the request ID. A 401 to the stored token calls `rejectAccountToken()`.
  - `errors.ts`: `ApiRequestError`, with the status and `code`, `ServerUnreachableError`, and `userMessage()`, which turns such an error into the text for the user: the feature's own text for the code, its fallback for the other codes, and `SERVER_UNREACHABLE_MESSAGE` for a missing response. It is pure, so `LoadError` calls it while rendering, and no feature tests the error classes itself. A module of its own, because `queryClient.ts` needs the errors and `client.ts` needs the query client, through `authState.ts`.
  - `authState.ts`: every change of the stored token, from creating a catalog to signing out or deleting it. `useAuthState` holds, in memory only, whether the server rejected the token and the new catalog whose token the start screen still shows.
  - `queryClient.ts`: the app's `QueryClient`, at module level, so that code outside React can clear the cache. Queries retry network errors and 5xx responses, never 4xx.
  - `schema.gen.ts`: the types generated from `../backend/openapi.json`. Never edit it by hand. Biome skips it.
- `src/utils/imageUtils.ts`: resize, rotate and crop, and data URL conversion. `src/utils/formatUtils.ts`: `things()`, a number of things as the person reads it, "1 thing" or "5 things", and the token counts.
- `src/vite-env.d.ts`: the types of the `VITE_` variables. Declare every new one there.

For anything not listed here, read the code rather than old notes.

## Data rules

- **No direct API calls for the catalog from UI code.** Components read the catalog through the query hooks in `itemQueries.ts` and write through its mutation hooks, which call `itemApi.ts`. A write anywhere else would leave the screens showing stale data.
- Every item write goes through `saveItemWithPhoto()`:
  - It sends the item with `PUT /api/items/{id}`, and a photo with `PUT /api/items/{id}/photo`. The server validates the item and makes the 256 px thumbnail.
  - An empty photo leaves the stored photo alone, and the save hook sends none when the photo equals the cached one.
  - A new item is written before its photo. A stored item gets its photo first, so that a failed upload leaves the item as it was.
- **Photos:** a full photo comes from `GET /api/items/{id}/photo` and is kept as a data URL. The chat's item photos and the capture review's similar items use `item.thumbnail`, through `ItemThumbnail` in `features/inventory/`, and only the item dialog loads the full photo. When you change photo behavior, check both paths.
- **Failures:** a failed load shows `LoadError` with a retry button, and so does the chat's failed send. A failed save or delete shows an alert and stays on the screen, so the user's input is not lost.
- **Canvas work:** use `imageUtils.ts`. Never duplicate canvas logic in components.
- **No normalization on read:** the API validates every item it stores, so the app takes its fields as they are. The editor's `itemDraft.ts` parses its inputs with the domain helpers, such as `normalizeAnnualUpkeep` and `normalizeDaysBetweenUses`, and sends only values that the API accepts: the API's rules are in `../backend/app/catalog/fields.py`.
- **Versioned persistence:** changing persisted settings needs a `useUserStore` version bump with a migration. `Item` changes go through the backend, whose checklist is in `../backend/AGENTS.md`.
- **Pitfalls:**
  - `purchaseDate === UNKNOWN_PURCHASE_DATE_VALUE` (`-1`) means the date is unknown. Check for it before any date math.
  - `daysBetweenUses === 0` means the item is never used. Skip such items in cost-per-use.
  - `storedIn` must never equal the item's own ID.

**Adding or changing an item field** means updating the whole path, in this order:

1. `itemTypes.ts` in `src/item/`: the field, in `ItemFields`
2. the field's file beside it
3. `itemDraft.ts` and `ItemEditDialog.tsx` in `features/inventory/`, and a field component if the field needs one
4. the backend, which stores the items: its checklist is in `../backend/AGENTS.md`

## UI rules

- **The app's style is Heather and Mist,** Heath for short ([style guide](../docs/style-guide.md), [ADR-0020](../docs/adr/0020-heather-and-mist.md)). Every UI change follows the guide: Tailwind's classes and the tokens' in the components, no stylesheet rules of its own, a look checked in the light and the dark theme, and the guide's [checks](../docs/style-guide.md#checks) printing nothing over `src/`.
- shadcn/ui is the base for UI primitives, and the app restyles them in place ([ADR-0020](../docs/adr/0020-heather-and-mist.md)). A file of `src/components/ui/` changes only in its classes and variants, to the guide's, and keeps shadcn's structure and behaviour. A primitive comes in with `npx shadcn add` and is restyled in the same change; the command never runs again over a file that exists, because it would overwrite the restyle.
- **Reusable field components** are controlled and value-based: `value` plus `onChange(value)`.
  - Their public props never expose DOM event or element types. Refs and events stay internal.
  - Parsing and formatting of typed inputs stay outside the fields: a number is typed as text into `TextField type="number"`, and `itemDraft.ts` or the settings turn the text into the number.
  - `FieldBaseProps` in `src/components/fields/types.ts` holds what every field takes, and nothing that no caller passes. A prop one field needs, such as the text field's `autoFocus`, is that field's own.
- Fields may receive `invalid` and `errorMessage` for presentation only. The editor decides what is valid, and `itemDraft.ts` turns its draft into values that the API accepts.
- Give every new user-visible interactive element a stable kebab-case `data-test-id`.

## Tests

- **Do not add or update Playwright specs unless the task asks for them.**
- **Writing specs:**
  - Interact through visible controls and `data-test-id`. Playwright's `testIdAttribute` is set to `data-test-id`.
  - Reuse the helpers in `tests/utils/`.
  - Run the targeted spec. Broaden the run when you touch shared editor, catalog, routing or image code.
- **Current state:**
  - Playwright runs Desktop Chrome at 1280 by 720, so the specs see the desktop's layout, such as the item as the panel beside the chat.
  - Every spec mocks the API with `page.route`, so none needs a backend. A request left unmocked goes through the dev server's proxy to the backend: one running on :8000 answers 401 to the test's token, which brings back the start screen, and without one the proxy's error hides the gap. A new read on a page therefore needs its mock in each spec that opens the page.
  - `tests/capture-recognition.spec.ts` covers recognition, *Needs a look* and its answer, the usage statistics, and the end of the review: saving the kept items as edited, cancelling, and a failed save. Before each test it stores a token and mocks `GET /api/items` and `POST /api/items/duplicates`, which the capture screen calls. The glob `**/api/items` does not match the second. Saving or cancelling the review returns to the home page, so it mocks the trials too, with `mockNoTrials()`. Each test mocks `/api/recognize`, or for the statistics the reads of Settings, `/api/accounts/me`, `/api/usage` and `/api/profile`; the spec runs in the `en-US` locale, in which the usage test reads its dates and token counts. The save tests catch the item writes with a regex, because the glob `**/api/items/*` would catch the duplicate check too.
  - `tests/item-dialog.spec.ts` covers the item dialog opened by its URL: no arrows and closing to the chat, a missing item, a failed load with its retry, editing the fields and a failed edit, deleting after the confirmation, and adding a rotated photo. Before each test it stores a token and mocks the reads of the home page under the dialog: `GET /api/items`, and the trials with `mockNoTrials()`. `mockStoredItem()` serves one item without a photo as the server stores it, applies its PUTs and DELETE, and keeps the writes in order.
  - `tests/account-start.spec.ts` covers the start screen: creating a catalog, a known and an unknown token, the notice after a 401, and in Settings, deleting the catalog and saving the notes about the person, which sends a kept note as it was, without its time. It mocks `GET /api/items`, which the chat on the home page reads, the trials above the chat with `mockNoTrials()`, and where a test opens Settings, `/api/usage` and `/api/profile` too.
  - `tests/assistant-chat.spec.ts` covers the chat: an answer with its items, sources and tool calls, the whole conversation in the second request, the progress line, a failed request with its retry, the item dialog, which a cited item opens beside the chat, whose arrows page through the answer's items, and whose closing keeps the conversation, and the location: the offer to share it when the answer needs it, the turn "Use my location" with the rounded location in that request and the next, the Open-Meteo credit, and the notice when the browser denies the location. It fixes the clock, so that each request's `today` is known, grants and sets the geolocation on the context where a test shares it, stores a token and mocks `GET /api/items`, which the chat reads for the thumbnails, the trials above the chat with `mockNoTrials()`, and `POST /api/assistant/messages`, whose mock answers as the server does, with a stream of events from `runEvents()`: a step for each tool call, then the answer, or the error. The dialog test mocks `GET /api/items/{id}` too, and answers the photo with a 404.
  - `tests/theme.spec.ts` covers the theme: Auto following the system's scheme as it changes; a theme chosen in the menu over the system's, with the menu still open, and kept on a reload whose app never loads, by `public/theme.js` alone, which guards that the script reads the store's key and field; and the choice from the keyboard. It stores a token and mocks `GET /api/items` and the trials with `mockNoTrials()`.
  - `tests/utils/account-utils.ts` has `makeToken()`, which generates a token at run time, and `storeAccountToken()`, which stores it before each load of the page, keeping what else the app stored, such as the theme. A spec that opens the app past the start screen needs both.
  - `tests/utils/photo-utils.ts` has `uploadPhoto()`, which sends a file through the file chooser.
  - `tests/utils/item-utils.ts` has `makeApiItem()`, a stored item as the API returns it.
  - `tests/utils/trial-utils.ts` has `mockNoTrials()`, which answers the home page's read of the active trials with none. A spec that opens the home page needs it.
  - A failed query shows its error only after the query client's three retries, about seven seconds, so such a test waits longer.
  - `tests/assets/` holds the synthetic demo photos.

## API rules

- The API types come only from `src/api/schema.gen.ts`. When `../backend/openapi.json` changes, run `npm run api:types` and commit the regenerated file with the change.
- The generated file is committed, so a copy of `frontend/` builds without `backend/`.
- Every module that sends requests is a `*Api.ts` file: `src/item/itemApi.ts` for the item API, and `features/<feature>/<name>Api.ts` for a feature's own calls, `accountApi.ts`, `assistantApi.ts`, `profileApi.ts`, `recognitionApi.ts`, `declutteringApi.ts`, `sessionsApi.ts`, `trialsApi.ts` and `usageApi.ts`. They send through `apiRequest()`, `apiRequestBlob()` or `apiRequestEvents()` in `src/api/client.ts`, never through `fetch`. Components call their functions and hooks, never `apiRequest()` itself.
- The frontend owns every user-facing error text and picks it by the error `code`. Never show the API's `message` or `details`, which are for developers. A feature gives `userMessage()` the texts of the codes that mean something to it and one fallback for the rest. `ERROR_CODES` in `errors.ts` lists every code, so a new backend code fails `tsc` there.
- The frontend calls only our API. Biome's `noRestrictedImports` rule rejects `@supabase/**` imports ([ADR-0007](../docs/adr/0007-postgres-pgvector.md)).

## Code rules

- Do not use `any` or `@ts-ignore`. Fix the underlying cause.
- Do not add another state library beyond Zustand and TanStack Query without asking first.
- **Naming:**
  - PascalCase for component files
  - camelCase for utility and domain files
  - a `use` prefix for hooks
  - SCREAMING_SNAKE_CASE for top-level constants
