# ADR-0029: The items' pictures load as they show, and stay on the device until they change

**Status:** Accepted · 2026-10-25 · Updated 2026-11-21

## Context

- **The list carried every picture.** `GET /api/items` held each item's thumbnail as a data URL, about 14 KB in base64 and some 90% of the response: 1.5 MB at 100 items and 15 MB at 1,000. The app fetched the list again on each mount and each return to the tab, so at 1,000 items and 20 fetches a day, about 9 GB a month left Postgres, beyond the 5 GB of egress of Supabase's Free plan, and as much went through Render.
- **The full photo,** about 90 KB at 1,024 pixels, downloaded again each time a card opened.
- **The pictures are sealed at rest** ([ADR-0028](0028-encryption-at-rest.md)), and the API answers them `private, no-store`, so that no cache keeps a copy that the app cannot remove.
- **The alternatives weighed:**
  - **The browser's HTTP cache,** with a URL per version and a long `max-age`: a script cannot empty it on Sign out, and in the cloud the API is on another origin, where a request with the token is preflighted, so a cached picture would still cost a request.
  - **A service worker:** the same store with more machinery, and the app has none.
  - **IndexedDB:** the same as Cache Storage for this, with a clumsier API for blobs.
  - **Opening the sealed pictures in the browser,** with the account key unwrapped from the token: it needs the key, the account's ID and the bucket in the browser, and a revision of ADR-0028. It stays in the [backlog](../backlog.md#the-pictures-opened-in-the-browser).

## Decision

- **The list carries no picture.** An item carries `photoVersion`, the random part of its photo's name in the store, new with each upload, or null without a photo, and a trial carries its item's as `itemPhotoVersion`.
- **The thumbnail has a route of its own,** `GET /api/items/{id}/thumbnail`, which answers the JPEG as `GET /api/items/{id}/photo` answers the photo, both `private, no-store`. The thumbnail's column is deferred, so only that route reads it.
- **The app keeps each picture in the browser's Cache Storage,** `loot-explorer-pictures`, under the item's ID, the picture's kind, thumbnail or photo, and its version:
  - **A thumbnail loads once it comes near the window,** in the catalog page's grid, the chat's cards, the trials, decluttering and Before you buy: from the device, or else from the API, and then it is kept.
  - **The full photo loads with the card** the same way.
  - **A photo that the app uploads is kept at once,** under the version that the upload returns, so it never downloads back.
  - **The pictures are data URLs in the page,** which the Content Security Policy already allows.
- **The device keeps a picture until it changes or the catalog closes:**
  - Each load of the list deletes the pictures whose version no item has any more.
  - *Sign out*, the deletion of the catalog and a token that the server rejects empty the store.
- **The list stays fresh for five minutes.** Every catalog write in the tab invalidates it, the assistant's `update_item` included, so it goes stale only for a change on another device.

## Consequences

- **The list carries the fields alone,** about a tenth of what it did, and a picture downloads once per device and version.
- **The pictures sit on the device unsealed while the catalog is open there.** Whoever has the device and the browser's profile reads them, as they can read the token in `localStorage`, which opens all of them anyway. *Sign out* removes them; closing the tab does not.
- **A change on another device shows within five minutes,** or at the next write in this tab.
- **A picture can be newer than its version:** the routes answer the current photo, so a device that asks by an old version keeps the new picture under it, until the list brings the new version and the next load deletes the old one.
- **Without Cache Storage,** outside a secure context such as a phone on the local network over HTTP, every picture downloads each time it shows.
- **A browser may empty the store,** as Safari does after seven days without a visit, and the pictures then download again.
- **No new dependency and no new external service.**
