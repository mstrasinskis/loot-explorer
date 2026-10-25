# Minifull frontend

The React app for Minifull: photo capture, review of recognized items, the item catalog, the assistant chat with dictation, and settings. It is a Vite single-page app built with React, TypeScript, Tailwind CSS and shadcn/ui.

## Setup

Node.js 20.19 or newer is required.

```bash
npm ci
npm run dev
```

The dev server runs on http://localhost:5173 and proxies `/api` to the Minifull backend at http://127.0.0.1:8000.

To call a backend on another origin, copy `.env.example` to `.env` and set `VITE_API_BASE_URL`. The backend must list the app's origin in `CORS_ALLOWED_ORIGINS`. Every `VITE_` value ends up in the public bundle, so never put a secret there.

On Render, the Blueprint `render.yaml` at the repository root builds the app with `npm ci --include=dev && npm run build` on Node 24 and publishes `dist/` as a static site, with `VITE_API_BASE_URL` set to the backend's URL in Render's dashboard ([runbook](../docs/deployment.md)). The build needs nothing outside `frontend/`.

## Scripts

| Script | Purpose |
|--------|---------|
| `npm run dev` | Vite dev server |
| `npm run dev-host` | The same, exposed on the local network, for testing the camera on a phone. It exposes the `/api` proxy too, so use it only on a trusted network. A browser records only in a secure context, so dictation does not work over it. |
| `npm run build` | Type check with `tsc -b`, then a production build into `dist/` |
| `npm run lint` | Biome lint and format check |
| `npm run format` | Apply Biome formatting |
| `npm run api:types` | Regenerate `src/api/schema.gen.ts` from `../backend/openapi.json`. It needs the whole repository. |
| `npm run test:e2e` | Playwright tests in Chromium |
| `npm run preview` | Serve the production build |

## Data

- The app starts with an account. Its start screen creates one on the backend, opens one by its token, or signs in with a passkey that Settings added, which opens a sign-in of 30 days in the token's place.
- The item catalog, photos included, lives on the backend, which the app reaches through `/api`. The token, or the sign-in's secret, and the settings live in `localStorage`.
- Settings can delete the catalog. The backend removes the account with its items, photos and statistics, and the token stops working at once.
- Recognition goes through the Minifull backend. The app posts the photo to `/api/recognize` and never contacts OpenRouter itself. The backend checks the photo for personal data first, and the review says what the check found when it turns the photo away.
- The photo editor posts a new photo to `/api/photos/check`, and keeps it only once the check accepts it.
- The backend records every billed recognition request and privacy check, including a failed one. Settings shows the totals, with what the privacy checks cost apart.
- Dictation records in the browser and posts the recording to `/api/transcribe`, which returns its text for the message field. Settings shows what the transcriptions cost apart.

### Storage locations

Items can be marked with `isContainer: true` when they represent a real storage place, such as a box, shelf, drawer, bag or case. Other items can then store the container item's UUID in `storedIn`, which keeps the relationship stable even when the container is renamed.

New items default to `storedIn: ""` and `isContainer: false`. The API requires both fields, and rejects a `storedIn` that is not an item ID or is the item's own.
