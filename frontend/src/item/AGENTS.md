# AGENTS.md — frontend/src/item

The code map of `src/item/`. [frontend/AGENTS.md](../../AGENTS.md) holds the frontend's commands and rules, and this file never repeats them.

## Code map

- `src/item/`: the item, which every feature reads.
  - `itemTypes.ts`: `ItemFields`, what the app sends, `ItemToSave` and `Item`, a stored item.
  - `itemCategory.ts` and `itemColor.ts`: the two closed lists, each a record keyed by its union from `schema.gen.ts`, so a value that the backend adds fails `tsc` until it has its row. `src/features/inventory/categoryIcons.ts` is keyed the same way.
  - `itemMark.ts`: the two marks, with their words and icons.
  - `note.ts`, `noteDraft.ts`, `itemFunction.ts` and `functionDraft.ts`: the notes and the functions, and their drafts in an editor. Applying the drafts sends an unchanged entry as it was and a new or changed text as the user's. It leaves out blank entries and repeats, which the API refuses.
  - `itemPurchaseDate.ts` and `daysBetweenUses.ts`: the other fields' constants and parsing helpers.
  - `itemApi.ts`: every request to the item API.
  - `itemPictures.ts`: the pictures on the device, in Cache Storage by item, kind and `photoVersion` ([ADR-0029](../../../docs/adr/0029-pictures-on-the-device.md)). The server's answers forbid the HTTP cache, so this store is the only one. A failure of the store only means another download.
  - `itemQueries.ts`: the TanStack Query hooks over `itemApi.ts`.
    - Every item query key starts with the `items` prefix, and every catalog write invalidates it. `invalidateItems()` does so after a write outside the item API, such as the assistant's.
      - A successful delete leaves out the deleted item's own queries. Its dialog is still open, and their refetch would get 404.
    - The duplicate check is a billed model call, so it sets `staleTime: Infinity`, or a window that regains focus would repeat it.
    - `useAllItems()`, the list, carries no picture. It stays fresh for five minutes, because every write in the tab invalidates it. Each load deletes the pictures on the device that no item shows any more.
    - The pictures, `useItemThumbnail()` and `useItemPhoto()`, have keys outside that prefix, with the photo's version, so saving an item's fields loads no picture again and a new photo has new keys. They never go stale. The save hook puts an uploaded photo under its new version, in the cache and on the device.
