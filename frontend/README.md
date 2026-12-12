# Loot Explorer frontend

The React app for Loot Explorer: photo capture, review of recognized items, the item catalog, the assistant chat with dictation, and settings. It is a Vite single-page app built with React, TypeScript, Tailwind CSS and shadcn/ui.

## Setup

Node.js 20.19 or newer is required.

```bash
npm ci
npm run dev
```

The dev server runs on http://localhost:5173 and proxies `/api` to the Loot Explorer backend at http://127.0.0.1:8000. A catalog opens with a passkey alone, so the backend's `BASE_URL` is `http://localhost:5173`, the dev server's address, or no passkey signs in ([backend README](../backend/README.md#configuration)). Touch ID or a password manager that keeps passkeys makes them there. Without either, Chrome DevTools' WebAuthn panel does: enable the virtual authenticator environment and add a `ctap2` authenticator on the `internal` transport with *Supports resident keys* and *Supports user verification*.

The app calls the API by its path alone, on the page's own origin: the dev server proxies `/api`, and an instance's backend serves the built app beside the API ([ADR-0033](../docs/adr/0033-one-image-with-sqlite.md)). Nothing configures another origin, and the backend allows none.

`npm run build` writes the static app to `dist/`, and needs nothing outside `frontend/`. The backend serves it, with the site's Content Security Policy, when its `STATIC_DIR` names that folder, as the image does.

## Scripts

| Script | Purpose |
|--------|---------|
| `npm run dev` | Vite dev server |
| `npm run dev-https` | The same over HTTPS, under the Mac's hostname, for a phone: its passkeys, camera, dictation and location, which need a secure context, since plain HTTP at a network address offers no way in. It exposes the `/api` proxy too, so use it only on a trusted network. [HTTPS on the local network](#https-on-the-local-network) has its setup. |
| `npm run build` | Type check with `tsc -b`, then a production build into `dist/` |
| `npm run lint` | Biome lint and format check |
| `npm run format` | Apply Biome formatting |
| `npm run api:types` | Regenerate `src/api/schema.gen.ts` from `../backend/openapi.json`. It needs the whole repository. |
| `npm run test:e2e` | Playwright tests with the API mocked, in Desktop Chrome and in WebKit on a phone |
| `npm run test:built` | The built app on the real backend, after `npm run build`, in the same two browsers. It starts the backend from `../backend/` on port 8011, so it needs the whole repository and uv. |
| `npm run screenshots` | The pictures of the repository's README, into `../docs/screenshots/`. [README pictures](#readme-pictures) has the details. |
| `npm run preview` | Serve the production build |

## README pictures

`npm run screenshots` takes the ten pictures of the repository's README, five screens at a desktop's size and a phone's, into `../docs/screenshots/`. It runs `screenshots/screenshots.spec.ts` with `playwright.screenshots.config.ts`, in Playwright's Chromium, on a dev server of its own on port 5177; `npm run test:e2e` never runs it. The pictures are the real frontend over sample API responses written by hand in `screenshots/`, not a model's output: no backend, model or paid call takes part. The clock, the locale, the time zone and the light theme are fixed, so two runs write the same files. The capture and *Your things*, the two screens of photographs, are JPEG files, and the other three PNG.

The sample catalog's photos are committed in `screenshots/photos/`: parts of the scenes in `../demo-stuff/` and photos of `../backend/seed/photos/`, which `node screenshots/cut-photos.ts` cuts and copies again when its list changes. It needs the whole repository.

## HTTPS on the local network

`npm run dev-https` serves the app over HTTPS on port 5173 of every interface, under the Mac's Bonjour name in lower case, such as `my-mac.local`, which `scutil --get LocalHostName` gives without `.local`. `DEV_HTTPS_HOST` names another host, such as one that the network's DNS resolves for a phone that cannot resolve `.local` names. Vite's banner prints the URL under the name; the URLs by IP address fail the certificate. A passkey made there belongs to that name.

The setup, once:

1. On the Mac, install [mkcert](https://github.com/FiloSottile/mkcert) and its root certificate authority, which Safari and Chrome then trust: `brew install mkcert`, then `mkcert -install`. Firefox needs `brew install nss` before it.
2. Make the certificate of the name in `.cert/`, which git ignores. The server refuses to start without it and prints this command with the name:

   ```bash
   mkdir -p .cert && cd .cert && mkcert "$(scutil --get LocalHostName | tr '[:upper:]' '[:lower:]').local"
   ```

3. On the phone, trust mkcert's root. `mkcert -CAROOT` prints its folder. Send the phone `rootCA.pem` and nothing else: `rootCA-key.pem` makes certificates that the Mac and the phone trust, so it never leaves the Mac. On an iPhone, AirDrop the file, install the profile in Settings → General → VPN & Device Management, then turn on full trust for it in Settings → General → About → Certificate Trust Settings. On Android, install it as a CA certificate in the security settings, whose place differs between makers.
4. Point the backend at the name: `BASE_URL` in `backend/.env`, with the name in lower case and the port, then restart the backend ([backend README](../backend/README.md#https-on-the-local-network)).

   ```
   BASE_URL=https://my-mac.local:5173
   ```

Then run `npm run dev-https` and open `https://my-mac.local:5173` on the phone, on the same network, and on the Mac too: while `BASE_URL` names the Mac, the passkeys of `http://localhost:5173` stop working, because the passkeys belong to the host of `BASE_URL` and a browser refuses a relying party that is not the page's host. `BASE_URL=http://localhost:5173` brings them back. A catalog whose passkeys belong to the other name comes in under this one with a recovery code, which `uv run python -m app.auth.recovery_code NAME` prints in `backend/`, and *Use a code*. Nothing has added a passkey from a real phone this way yet ([backlog](../docs/backlog.md#passkeys-on-real-devices)).

## Data

- The app starts with an account, which has a name and passkeys and no password. Its start screen creates one on the backend with a name and the passkey that the device makes, signs in with a passkey, or with *Use a code* takes a one-time code, from *Add a device* in Settings or from whoever runs the server, and makes a passkey of the device. Each opens a sign-in of the device for 30 days. Outside a secure context, where no browser makes a passkey, it offers no way in.
- The item catalog, photos included, lives on the backend, which the app reaches through `/api`. The sign-in's secret lives in the backend's HttpOnly cookie, which no script on the page reads. The settings, and when the device's sign-in expires, live in `localStorage`, and no secret does. The browser keeps the pictures that it loaded in its HTTP cache, and signing out empties it.
- Settings can delete the catalog, confirmed by a passkey of it. The backend removes the account with its items, photos and statistics, and every sign-in of it stops working at once.
- Recognition goes through the Loot Explorer backend. The app posts the photo to `/api/recognize` and never contacts OpenRouter itself. The backend sends it to the recognition model as it is.
- The photo editor keeps a new photo as its draft, and *Save* sends it to `/api/items/{id}/photo`.
- The backend records every billed recognition request, including a failed one. Settings shows the totals.
- Dictation records in the browser and posts the recording to `/api/transcribe`, which returns its text for the message field. Settings shows what the transcriptions cost apart.

### Storage locations

Items can be marked with `isContainer: true` when they represent a real storage place, such as a box, shelf, drawer, bag or case. Other items can then store the container item's UUID in `storedIn`, which keeps the relationship stable even when the container is renamed.

New items default to `storedIn: ""` and `isContainer: false`. The API requires both fields, and rejects a `storedIn` that is not an item ID or is the item's own.
