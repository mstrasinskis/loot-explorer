# AGENTS.md — frontend/src/item

The code map of `src/item/`. [frontend/AGENTS.md](../../AGENTS.md) holds the frontend's commands and rules, and this file never repeats them.

## Code map

- `src/item/`: the item, which every feature reads.
  - `itemTypes.ts`: `ItemFields`, what the app sends, `ItemToSave` and `Item`, a stored item.
  - `itemCategory.ts` and `itemColor.ts`: the two closed lists, each a record keyed by its union from `schema.gen.ts`, so a value that the backend adds fails `tsc` until it has its row. `src/features/inventory/categoryIcons.ts` is keyed the same way.
  - `itemMark.ts`: the two marks, with their words and icons.
  - `note.ts`, `noteDraft.ts`, `itemFunction.ts` and `functionDraft.ts`: the notes and the functions, and their drafts in an editor. Applying the drafts sends an unchanged entry as it was and a new or changed text as the user's. It leaves out blank entries and repeats, which the API refuses.
  - `itemPurchaseDate.ts`, `daysBetweenUses.ts` and `itemQuantity.ts`: the other fields' constants and parsing helpers. An item's price, upkeep and use are those of one of its `quantity`.
  - `itemApi.ts`: every request to the item API, and `itemPictureUrl()`, the address of a thumbnail or a photo with its `photoVersion` as `?v=`, for an `<img>`. A new photo has a new address, so the server lets the browser keep each one in its HTTP cache for good ([ADR-0029](../../../docs/adr/0029-pictures-on-the-device.md)).
  - `itemQueries.ts`: the TanStack Query hooks over `itemApi.ts`.
    - Every item query key starts with the `items` prefix, and every catalog write invalidates it. `invalidateItems()` does so after a write outside the item API, such as the assistant's.
      - A successful delete leaves out the deleted item's own queries. Its dialog is still open, and their refetch would get 404.
    - The duplicate check is a billed model call, so it sets `staleTime: Infinity`, or a window that regains focus would repeat it.
    - `useAllItems()`, the list, carries no picture. It stays fresh for five minutes, because every write in the tab invalidates it.
    - No query loads a picture: the components show its address. The save hook takes the stored photo by its address, and sends a photo only when the one to save differs from it.
