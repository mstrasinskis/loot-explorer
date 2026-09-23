# Saccus frontend

The React app for Saccus: photo capture, review of recognized items, the item catalog and settings. It is a Vite single-page app built with React, TypeScript, Tailwind CSS and shadcn/ui.

## Setup

Node.js 20.19 or newer is required.

```bash
npm ci
npm run dev
```

The dev server runs on http://localhost:5173 and proxies `/api` to the Saccus backend at http://127.0.0.1:8000.

## Scripts

| Script | Purpose |
|--------|---------|
| `npm run dev` | Vite dev server |
| `npm run dev-host` | The same, exposed on the local network, for testing the camera on a phone. It exposes the `/api` proxy too, so use it only on a trusted network. |
| `npm run build` | Type check with `tsc -b`, then a production build into `dist/` |
| `npm run lint` | Biome lint and format check |
| `npm run format` | Apply Biome formatting |
| `npm run api:types` | Regenerate `src/api/schema.gen.ts` from `../backend/openapi.json`. It needs the whole repository. |
| `npm run test:e2e` | Playwright tests in Chromium |
| `npm run preview` | Serve the production build |

## Data

- The item catalog lives in the browser's IndexedDB. Settings live in `localStorage`.
- Recognition currently calls OpenRouter from the browser, with a key entered in Settings. [Stage 1](../docs/plans/stage-1-backend-recognition.md) moves it to the backend.

### Storage locations

Items can be marked with `isContainer: true` when they represent a real storage place, such as a box, shelf, drawer, bag or case. Other items can then store the container item's UUID in `storedIn`, which keeps the relationship stable even when the container is renamed.

New items default to `storedIn: ""` and `isContainer: false`. Older stored items that do not have these fields are normalized to those defaults when read.
