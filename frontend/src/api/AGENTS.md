# AGENTS.md — frontend/src/api

The code map of `src/api/`. [frontend/AGENTS.md](../../AGENTS.md) holds the frontend's commands and rules, and this file never repeats them.

## Code map

- `src/api/`: the backend API.
  - `client.ts`: `apiRequest()`, `apiRequestBlob()` for an answer of bytes, such as a blurred photo, and `apiRequestEvents()` for server-sent events. Every request carries the client header, `X-Requested-With`, and no `Authorization`: the browser adds the sign-in's cookie, because the API shares the page's origin. A failed request is logged here once, with its request ID. A 401 to a request sent under the stored sign-in calls `rejectSignIn()` in `src/features/auth/authState.ts` with that sign-in's local ID, except for one sent `withoutSignIn`, such as a sign-in's with a passkey that the server does not know.
  - `errors.ts`: the error classes and `userMessage()`, which is pure, so `LoadError` calls it while rendering. A feature's own text for a code wins over the app's texts for `rate_limited` and `out_of_credit`, which every feature that calls a model shares. The module stands alone because `queryClient.ts` needs the errors and `client.ts` needs the query client, through `authState.ts`.
  - `queryClient.ts`: the app's `QueryClient`, at module level, so that code outside React can clear the cache. Queries retry network errors and 5xx, never 4xx.
    - Queries and mutations run with `networkMode: 'always'`. The default holds a request back while `navigator.onLine` is false, with no error and no end, and a server on the same machine or network answers without the internet anyway.
    - That mode turns `refetchOnReconnect` off, so it is set on again: a failed load reads again once the browser reports the network.
  - `schema.gen.ts`: the types generated from `../backend/openapi.json`. Never edit it by hand. Biome skips it.
