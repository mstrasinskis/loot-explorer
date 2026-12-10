# AGENTS.md — frontend/src/features/inventory

The code map of `src/features/inventory/`. [frontend/AGENTS.md](../../../AGENTS.md) holds the frontend's commands and rules, and this file never repeats them.

## Code map

- `ItemDialog.tsx`: the open item, a modal bottom sheet on the phone. On the desktop, from Tailwind's `lg` as `useIsDesktop()` in `src/hooks/` tells, it is a panel beside the page, not modal, which takes the focus when it opens.
- `ItemDetail.tsx`: the item's card inside it. The full photo loads after the card. The photo's editor opens only on a photo that has loaded, or on none, and a save of the fields sends no photo, so the stored one stays whether it loaded or not.
- `ItemMarkButtons.tsx`: *Loved* and *Rethink*, the only control that sets a mark, on the card and in the chat's groups. It saves through `useSetItemMark()` in `src/item/itemQueries.ts`, which shows the mark at once.
- `ItemThumbnail.tsx` and `StoredItemThumbnail.tsx`: a thumbnail, and a stored item's, loaded once `useInView()` in `src/hooks/` says it has come near the window.
- `ItemEditDialog.tsx`: the one editor of an item's fields, for the item dialog and the capture review. Only the form knows its draft, so the dialog reaches the form's *Discard changes?* confirmation through a ref. Nothing closes the editor while a save runs.
- `itemDraft.ts`: an item to the editor's draft and back to fields that the API accepts, with the note and function drafts of `src/item/`.
- `PhotoEditDialog.tsx`: the one editor of a photo, for the item dialog and the capture review.
- The editor's own fields, `PurchaseDateField`, `DaysBetweenUsesField`, `PriceModeControl` and `ColorDotSelector`, and `categoryIcons.ts`, the icon of each category.
