# AGENTS.md — frontend/tests

The rules of writing a spec, and what each spec covers. [frontend/AGENTS.md](../AGENTS.md) holds the frontend's commands and rules, and this file never repeats them.

## Specs

- **Writing specs:**
  - Interact through visible controls and `data-test-id`, which is Playwright's `testIdAttribute`.
  - Reuse the helpers in `tests/utils/`.
  - Run the targeted spec. Broaden the run when you touch shared editor, catalog, routing or image code.
- **Current state:**
  - Playwright runs Desktop Chrome at 1280 by 720, so the specs see the desktop's layout, such as the item as a panel beside the chat.
  - Every spec mocks the API with `page.route`, so none needs a backend. An unmocked request goes through the dev server's proxy. A backend running on :8000 answers 401 to the test's sign-in, which brings back the start screen, and without one the proxy's error hides the gap. So a new read on a page needs its mock in every spec that opens the page.
  - The home page needs `GET /api/items`, which the chat reads for its thumbnails, and the conversation, through `mockEmptyConversation()`. Settings needs `/api/accounts/me`, `/api/usage`, `/api/profile`, `/api/passkeys` and the version, through `mockVersion()`.
  - Playwright tries the route registered last first. A test that overrides a mock registers its route after it.
  - A query that fails with a 5xx or an unreachable server shows its error only after the query client's three retries, about seven seconds, so such a test waits longer. A 4xx fails at once.
  - `tests/capture-recognition.spec.ts`: recognition and its review, with the usage statistics and the review's history entry. It mocks `POST /api/items/duplicates` apart, because the glob `**/api/items` does not match it, and catches the item writes with a regex, because `**/api/items/*` would catch the duplicate check too. It runs in the `en-US` locale, in which the usage test reads its dates and token counts. The history tests open the review from the chat through `analyzeDemoPhotoFromChat()`, so that the chat's entry stands before the review's.
  - `tests/item-dialog.spec.ts`: the item dialog opened by its URL, its loading failures, editing, deleting, a rotated photo, and the questions before the editor drops changes. `mockStoredItem()` serves one item as the server stores it, applies its writes and keeps them in order.
  - `tests/catalog.spec.ts`: the catalog page, its search, chips and orders in the query string, an item open beside it, the tab's title, and a thumbnail kept on the device until *Sign out*. `mockCatalog()` serves each item with its pictures. The first test opens the page from the home page's menu.
  - `tests/account-start.spec.ts`: the start screen, and the Account and Passkeys sections of Settings. Its `beforeEach` stores no sign-in: the tests of the start screen begin there, and those of Settings store their own. The passkeys run on Chromium's virtual authenticator, which `addVirtualAuthenticator()` adds over CDP. `mockAccount()` answers Settings' reads for one secret and 401 for any other, and `answerInTurn()` answers a path's requests in turn and keeps them.
  - `tests/assistant-chat.spec.ts`: the chat, its answers, retries, cited items, the catalog read again after `update_item`, and the location. It fixes the clock, so that each request's `today` is known, and grants and sets the geolocation where a test shares it. `mockAssistant()` keeps the conversation as the server does and answers each message with the whole stream from `runEvents()` at once.
  - `tests/assistant-run.spec.ts`: a run step by step, an answer that arrives while the person is elsewhere, and a failed run's retry. `installAssistant()` replaces `fetch` for the assistant's path through an init script, because a Playwright route answers with the whole body at once. Each run stays open, and `sendStep()`, `sendAnswer()` and `sendError()` send its events one by one. The script answers the conversation's reads too.
  - `tests/catalog-archive.spec.ts`: Export and import in Settings, with *Replace catalog*. `mockServer()` answers the reads of the home page, the catalog page and Settings from a state that the import's mock changes. It catches the imports with a regex, because a glob misses the query string of `replace=true`. The export test fixes the clock, for the file's date.
  - `tests/theme.spec.ts`: Auto, a theme chosen in the menu and kept on a reload, and the keyboard. The reload test blocks `main.tsx`, so that `public/theme.js` applies the choice alone, which guards that the script reads the store's key and field.
  - `tests/dictation.spec.ts`: dictation in the assistant's chat and a Before you buy session, its failures, cancelling and the stop at a minute. It runs Chromium's fake microphone, with the flags `--use-fake-ui-for-media-stream` and `--use-fake-device-for-media-stream` and the permission granted, without which `getUserMedia` fails. An init script wraps `getUserMedia` to count the live tracks. The minute's test runs Playwright's clock, but the recorder records in real time.
  - `tests/offline.spec.ts`: a message sent and Settings opened without a network. `mockNetwork()` sets the context offline and fails every API request with a route registered after the others, because Playwright's routes answer a request before the browser's offline mode would.
  - `tests/settings-version.spec.ts`: the Version section of Settings, read without the sign-in, and a failed read kept to the section.
  - `tests/settings-chat-mode.spec.ts`: *Answers* in Settings. `mockServer()` answers Settings' reads with the mode it holds, and keeps the saves, which can hold or fail.
  - `tests/utils/account-utils.ts`: `makeSignInSecret()` makes a sign-in's secret at run time, and `storeSignIn()` stores it before each page load, keeping what else the app stored. A spec that opens the app past the start screen needs both.
  - `tests/utils/assistant-utils.ts`: `mockEmptyConversation()` answers the read of the conversation with none and passes the path's other requests on.
  - `tests/utils/item-utils.ts`: `makeApiItem()`, a stored item as the API returns it.
  - `tests/utils/photo-utils.ts`: `uploadPhoto()` sends a file through the file chooser.
  - `tests/utils/version-utils.ts`: `mockVersion()` answers the health check with `HEALTH`, a made-up version and source.
  - `screenshots/` uses `makeSignInSecret()`, `storeSignIn()` and `uploadPhoto()` too.
  - `tests/assets/` holds the synthetic demo photos.
