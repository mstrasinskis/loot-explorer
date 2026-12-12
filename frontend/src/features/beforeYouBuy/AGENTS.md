# AGENTS.md — frontend/src/features/beforeYouBuy

The code map of `src/features/beforeYouBuy/`. [frontend/AGENTS.md](../../../AGENTS.md) holds the frontend's commands and rules, and this file never repeats them.

## Code map

- `useBeforeYouBuyCamera.ts`: the camera of the header's *Before you buy*. It must run in the click handler itself, or the mobile browser refuses the camera. The photo goes to `/before-you-buy` resized, in `location.state`, and a new photo taken there replaces the old one's history entry. The photo as taken stays in memory, as for the capture ([capture/AGENTS.md](../capture/AGENTS.md)), and the crops are cut from it through `photoAsTaken()`.
- `BeforeYouBuy.tsx`: the photo's page. The recognition is a billed call, so it runs as a query keyed by the history entry, once per photo. A single thing found starts its session at once, but only on this visit's recognition, not a cached one. The session's page replaces the photo's entry, so going back skips the recognition.
- `BeforeYouBuySession.tsx`: a session, at `/before-you-buy/sessions/:id`. The opening message is the app's, so the thread leaves it out. Leaving keeps the session open.
- `beforeYouBuyApi.ts`: the requests under `/api/before-you-buy/`. `useStartSession()`, which the chat's *Think it over* uses too, and `useSendMessage()` put their answers in the session's query cache. Each deadline is longer than the backend's, so the backend's 504 arrives first.
