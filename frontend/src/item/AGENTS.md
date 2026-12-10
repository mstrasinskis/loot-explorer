# AGENTS.md — frontend/src/item

The code map of `src/item/`. [frontend/AGENTS.md](../../AGENTS.md) holds the frontend's commands and rules, and this file never repeats them.

## Code map

- `src/item/`: the item, which every feature reads.
  - `itemTypes.ts`: the types `ItemFields`, what the app sends, `ItemToSave`, the fields with the ID that the client makes, and `Item`, a stored item with what the server set.
  - `itemCategory.ts` and `itemColor.ts`: the two closed lists. Each takes its union from `schema.gen.ts` and keeps one record keyed by it, the category labels and the color swatches, so a value the backend adds fails `tsc` until it has its row there. `ITEM_CATEGORIES` and `ITEM_COLORS`, the pickers' orders, are the records' keys. The category icons, in `features/inventory/categoryIcons.ts`, are keyed the same way.
  - `note.ts`: `Note`, a note as the app saves it, which is the API's input shape, an item's or the person's, `MAX_ITEM_NOTES`, and `noteKey()`, a note's identity within its list, its text and its related item. `noteDraft.ts`: `NoteDraft`, a note in an editor, `newNoteDraft()`, `buildNoteDrafts()` and `applyNoteDrafts()`, which turns the drafts back into notes: a note whose text stayed is sent as it was, a new or changed text as the user's, and blank and repeated notes are left out.
  - `itemFunction.ts`: `ItemFunction`, a function of an item as the app saves it, which is the API's input shape, what the item can do and who wrote it, and `MAX_ITEM_FUNCTIONS`. `functionDraft.ts`: `FunctionDraft`, `newFunctionDraft()`, `buildFunctionDrafts()` and `applyFunctionDrafts()`, as the note drafts, with a function's text as its identity.
  - `itemPurchaseDate.ts` and `daysBetweenUses.ts`: the other fields' constants and the helpers that the forms parse their inputs with.
  - `itemApi.ts`: every request to the item API: the reads, `getItemPicture()`, a thumbnail or a full photo by its item's `photoVersion`, from the device or else from the API, `saveItemWithPhoto()`, which returns the item as stored, `deleteItem()`, and `findDuplicates()`, for `POST /api/items/duplicates`.
  - `itemPictures.ts`: the pictures on the device, in the browser's Cache Storage under the item, the kind and the version ([ADR-0029](../../../docs/adr/0029-pictures-on-the-device.md)): `readPicture()`, `keepPicture()`, `prunePictures()`, which keeps only the current versions of the items listed, and `clearPictures()`. A failure of the store only means another download.
  - `itemQueries.ts`: the TanStack Query hooks over `itemApi.ts`.
    - Every item query key starts with the `items` prefix, and the mutation hooks invalidate it.
      - A successful delete leaves out the deleted item's own queries. Its dialog is still open, and their refetch would get 404.
    - The duplicate check is a billed model call, so it sets `staleTime: Infinity`. Only a catalog write or a retry asks again.
    - The list, `useAllItems()`, carries no picture, stays fresh for five minutes, because every write in the tab invalidates it, and deletes the pictures on the device that no item shows any more each time it loads.
    - The pictures, `useItemThumbnail()` and `useItemPhoto()`, have keys of their own, outside that prefix, with the photo's version, so that saving an item's fields loads no picture again and a new photo has new keys; they never go stale. The save hook puts an uploaded photo under its new version, in the query's cache and on the device.
