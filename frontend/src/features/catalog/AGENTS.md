# AGENTS.md — frontend/src/features/catalog

The code map of `src/features/catalog/`. [frontend/AGENTS.md](../../../AGENTS.md) holds the frontend's commands and rules, and this file never repeats them.

## Code map

- `Catalog.tsx`: the page at `/things`, *Your things* in the header's menu, and the layout of the item under it.
  - The page reads the whole catalog through `useAllItems()`, and filters and sorts it in the browser.
  - The view lives in the layout's state, which stays mounted under an open item. The query string mirrors it, replacing the entry, and only while no item is open, so a view changed beside an open item holds once the item closes.
  - Each tile links to the item's route with the IDs of the items shown, so the dialog pages through them. A tile's photo is a lazy `<img>` of its address from `itemPictureUrl()`, which the browser loads once it comes near the window, and a photo that fails gives way to the category's icon.
- `catalogView.ts`: the view, `readCatalogView()` from the query string and `viewItems()`, the filter and the order.
