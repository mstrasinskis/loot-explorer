# ADR-0008: The server holds the catalog and its photos

**Status:** Accepted · 2026-09-24

This ADR settles D1 and D2 from the [roadmap](../roadmap.md). It supersedes the PRD's decision to keep all data in the browser.

## Context

Today the catalog lives only in the browser, in IndexedDB. The PRD kept it there "to avoid legal issues". Search (Stage 4) and the assistant (Stage 5) need the whole catalog on the server, and token accounts ([ADR-0006](0006-token-accounts.md)) give every catalog an owner there. Two questions were open:

- **D1:** after Stage 3, is the server or IndexedDB the catalog's source of truth?
- **D2:** are the photos of confirmed items stored on the server, or kept only in the browser?

There are no users and no stored catalogs yet, so neither answer needs a data migration.

## Decision

- **The server is the only source of truth for the catalog** from Stage 3a.
  - The frontend reads and writes items only through the API.
  - After the switch, the Dexie catalog code and its dependencies are deleted, including the IndexedDB export and import in Settings → Storage.
  - Settings stay in the browser's `localStorage`.
- **No offline writes.** Changing the catalog needs the server. A sync engine is out of scope. The service worker keeps caching only the app shell. *(The service worker left the app on 2026-10-03: without the server, the cached shell had nothing to show.)*
- **Photos are stored on the server:**
  - The server keeps the confirmed crop of each item as its full photo, and generates the thumbnail from it.
  - Original capture photos are not kept by default.
  - Full photos are files, reached through one storage module ([ADR-0007](0007-postgres-pgvector.md)). Thumbnails may live in the item row, because the item list returns them inline. *(From Stage 7, the module is the `PhotoStore` interface: files on the author's machine, objects in a private Supabase Storage bucket in the cloud ([ADR-0013](0013-render-and-supabase.md)).)*

## Consequences

- Search and the assistant see the whole catalog, including its photos, and every device that has the token sees the same catalog.
- The catalog cannot be changed offline. Without the server, the app shows only what the current page has already loaded.
- The server holds photos of personal belongings, and a photo can identify a person. The privacy terms (D3) must be settled before any non-local deployment; see [backlog.md](../backlog.md#privacy-and-legal-terms-d3).
- Backups cover the database and the photo directory together: `pg_dump` for the operator from Stage 3a, and the export and import through the API from Stage 3b. *(The export and import left Stage 3b on 2026-09-27. The dump and the directory copy are the backup.)*
- Discarding the original photo means a crop cannot be redone later from the original.
