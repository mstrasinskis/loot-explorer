# ADR-0008: The server holds the catalog and its photos

**Status:** Accepted · 2026-09-24 · Updated 2026-10-25

This ADR settled D1 and D2 from the [roadmap](../roadmap.md), and superseded the PRD's decision to keep all data in the browser.

## Context

Before this decision the catalog lived only in the browser, in IndexedDB. The PRD kept it there "to avoid legal issues". Search and the assistant need the whole catalog on the server, and token accounts ([ADR-0006](0006-token-accounts.md)) give every catalog an owner there. Two questions were open:

- **D1:** is the server or IndexedDB the catalog's source of truth?
- **D2:** are the photos of confirmed items stored on the server, or kept only in the browser?

There were no users and no stored catalogs yet, so neither answer needed a data migration.

## Decision

- **The server is the only source of truth for the catalog.**
  - The frontend reads and writes items only through the API.
  - The Dexie catalog code and its dependencies are gone, the IndexedDB export and import included.
  - Settings stay in the browser's `localStorage`.
- **No offline writes.** Changing the catalog needs the server, and a sync engine is out of scope. The app has no service worker: without the server, a cached shell had nothing to show.
- **Photos are stored on the server:**
  - The server keeps the confirmed crop of each item as its full photo, and generates the thumbnail from it.
  - Original capture photos are not kept.
  - Full photos live behind the `PhotoStore` interface: files on the author's machine, objects in a private Supabase Storage bucket in the cloud ([ADR-0013](0013-render-and-supabase.md)). Thumbnails live in the item row ([ADR-0007](0007-postgres-pgvector.md)), and an item carries only its photo's version ([ADR-0029](0029-pictures-on-the-device.md)).

## Consequences

- Search and the assistant see the whole catalog, including its photos, and every device that has the token sees the same catalog.
- The catalog cannot be changed offline. Without the server, the app shows only what the current page has already loaded.
- The server holds photos of personal belongings, and a photo can identify a person. The privacy terms (D3) must be settled before any non-local deployment; see [backlog.md](../backlog.md#privacy-and-legal-terms-d3).
- Backups cover the database and the photos together: `pg_dump`, plus a copy of the photo directory or a download of the bucket. There is no export through the API.
- Discarding the original photo means a crop cannot be redone later from the original.
