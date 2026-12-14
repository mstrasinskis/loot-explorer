# AGENTS.md — frontend/src/features/inventory

The code map of `src/features/inventory/`. [frontend/AGENTS.md](../../../AGENTS.md) holds the frontend's commands and rules, and this file never repeats them.

## Code map

- `ItemDialog.tsx`: the open item, a modal bottom sheet on the phone. On the desktop, from Tailwind's `lg` as `useIsDesktop()` in `src/hooks/` tells, it is a panel beside the page, not modal, which takes the focus when it opens.
- `ItemDetail.tsx`: the item's card inside it. The full photo, an `<img>` of its address, loads after the card. A photo that fails shows `LoadError`, whose retry mounts the image again, so that the browser asks again. The photo's editor opens only on a photo that has loaded, or on none, and edits it from its address: the canvas can read it, because it is the page's own origin. A save of the fields sends no photo, so the stored one stays whether it loaded or not.
  - *Blur background* and *Restore original*, `BackgroundBlurButton.tsx`, sit on the photo when the instance offers the blur ([ADR-0044](../../../../docs/adr/0044-background-blur-by-a-model-in-the-image.md)). `useItemPhotoBlur.ts` runs them, and holds the old photo until the card has loaded the new one, so that the photo never blanks; a failure shows under the photo, or in the editor while it is open. `OUT_OF_MEMORY_MESSAGE`, its text of `out_of_memory`, which the review shares, says that the server ran out of memory.
- `ItemMarkButtons.tsx`: *Loved* and *Rethink*, the only control that sets a mark, on the card and in the chat's groups. It saves through `useSetItemMark()` in `src/item/itemQueries.ts`, which shows the mark at once.
- `ItemThumbnail.tsx` and `StoredItemThumbnail.tsx`: a thumbnail, a data URL or an address, and a stored item's, from `itemPictureUrl()`. Each is a lazy `<img>` on a muted fill, which the browser loads once it comes near the window, and the name's initial stands in for none or a failure.
- `ItemEditDialog.tsx`: the one editor of an item's fields, for the item dialog and the capture review. Only the form knows its draft, so the dialog reaches the form's *Discard changes?* confirmation through a ref. Nothing closes the editor while a save runs.
- `itemDraft.ts`: an item to the editor's draft and back to fields that the API accepts, with the note and function drafts of `src/item/`.
- `PhotoEditDialog.tsx`: the one editor of a photo, for the item dialog and the capture review. With `backgroundBlur` it shows the blur's button beside the rotations, and turns a blurred photo's original, so that a saved turn drops the blur. `onSave` gives the quarter turns of a turned photo, by which the review turns the item's box, or null for a new photo.
- The editor's own fields, `PurchaseDateField`, `DaysBetweenUsesField`, `PriceModeControl` and `ColorDotSelector`, and `categoryIcons.ts`, the icon of each category.
