# AGENTS.md — backend/app/catalog

The code map of `app/catalog/`, and the rules of the item's fields. [backend/AGENTS.md](../../AGENTS.md) holds the backend's commands and rules, and this file never repeats them.

## Code map

- `app/catalog/`: the items, their content, notes, functions and photos.
  - `content.py`: the item's content: `ItemContent`, the payload, with `StoredFunction` ([ADR-0022](../../../docs/adr/0022-item-functions.md)). `dump_content()` and `load_content()` turn it into the payload's JSON and back. Every reader of the catalog takes an item, with its notes, through `open_item()`. A picture's URL carries `photo_version()`, new with each upload, in `v`, so the browser's cache keeps each photo's pictures ([ADR-0040](../../../docs/adr/0040-the-sign-in-in-a-cookie.md)).
  - `fields.py`: the item's vocabulary and the rules of its fields, which recognition, the search and the assistant import. Only the person sets a `Mark` ([ADR-0036](../../../docs/adr/0036-decluttering-in-the-chat.md)). Nothing writes the note source `decluttering` any more, but old notes keep it.
  - `handles.py`: `handle()` and `parse_handle()`, an item's handle, its number with a check letter, such as `23K`, by which the models name it ([ADR-0019](../../../docs/adr/0019-item-handles.md)).
  - `schemas.py`: `ItemInput` and `Item`, with their notes and functions. `Item` carries `photoVersion`, `originalPhotoVersion` when its photo is blurred, and no picture.
  - `notes.py`: the notes of an item, or of the person for no item. `replace_notes()` reads the list under the write lock, and keeps every note that the new list repeats, by its text and related item, with its source and time. `related_item_problems()` refuses a link to the item itself or to an item that is not the account's.
  - `functions.py`: `merge_functions()`, which keeps the source, the time and the embedding of every function whose text the new list repeats.
  - `photos.py`: the thumbnails and `PhotoStore`, which keeps each photo in a folder of its account. A write syncs the file and its name to the disk before it returns, because the row that names the photo commits after it.
    - `prepare_photo()` encodes a photo again before the store keeps it, in its own type, upright as its EXIF said, with its colour profile and no other metadata, and makes its thumbnail from the same decoding. `prepare_blurred()` encodes the background blur's pixels as their original was, with its thumbnail. `make_thumbnail()` makes a thumbnail alone, for Before you buy. None writes metadata.
    - `photo_type()` is a stored photo's type by its name's extension.
    - `discard_photos()` and `discard_account_photos()` delete what a committed transaction let go of: an item's photo, a replaced one, the items' photos of a replacing import, a deleted account's folder ([ADR-0041](../../../docs/adr/0041-photos-deleted-after-the-commit.md)). They never raise, and log a failure by its type alone.
  - `photo_sweep.py`: `sweep_photos()`, which the lifespan runs once before the first request. It deletes the files that neither an `items.photo_file` nor an `items.original_photo_file` of their account names, the folders of the accounts that no longer exist and the `*.tmp` files, and leaves anything that is no account's folder. It never raises, and logs counts, never a path.
  - `service.py`: the queries, each filtered by the account. A photo is written before the commit that names it, and the old one deleted after that commit, so a row never names a missing photo.
    - A blurred photo keeps the photo as it was in `original_photo_file` ([ADR-0044](../../../docs/adr/0044-background-blur-by-a-model-in-the-image.md)). `set_blurred_photo()` makes the blurred file the photo under the write lock, unless the photo changed while the blur ran, and `restore_original_photo()` puts the original back. A new photo replaces both, with the original that came with it or none, and a deletion takes both.
  - `router.py`: `GET /api/items`, `GET`, `PUT` and `DELETE /api/items/{id}`, `GET` and `PUT /api/items/{id}/photo`, `GET /api/items/{id}/thumbnail` and `GET /api/items/{id}/original-photo`. The two GETs of the pictures, which an `<img>` loads, need no client header, read no `v`, and answer `private, max-age=31536000, immutable`. The original of a blurred photo, which only the photo's editor reads, needs the client header and is not cached. The photo's `PUT` takes in `original` the photo as it was before the capture review blurred it. A `PUT` of an item embeds it in background tasks after the response.

## Rules

- **Item validation:** the item API refuses an invalid value rather than normalizing it, with a `FieldError` per problem. A rule of its own, such as `stored_in_self`, has a code of its own. The frontend trusts what the API returns and normalizes nothing on read.
- **The lists of the catalog:** `Category` and `Color` in `fields.py` are closed lists, stored as strings. Adding or removing a value takes the `Literal`, the frontend's rows for it and the regenerated contract, with no data migration. After a removal, an account with an item that holds the value fails `GET /api/items`, and such items are deleted ([backlog.md](../../../docs/backlog.md#data-that-no-longer-fits-the-model)).
- **Adding an item field** follows the checklist in [frontend/AGENTS.md](../../../frontend/AGENTS.md), and on this side:
  1. `ItemContent` in `content.py`, under the field's name, with a default in `load_content()` for the payloads stored before it, as `mark` has, and its line in `item_content()` of `service.py`. The payload is one JSON column, so the field needs no migration. A field that a query must filter or sort in the database needs a column of its own.
  2. `ItemInput` in `schemas.py`, with the field's rules, and a list or a rule of its own in `fields.py`. The notes are the exception: rows of their own, which `replace_notes()` writes.
  3. the items in `seed/items.json`, if the field is required
  4. `openapi.json`, and the frontend types from `npm run api:types`
