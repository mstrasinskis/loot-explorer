# AGENTS.md — backend/app/archive

The code map of `app/archive/`. [backend/AGENTS.md](../../AGENTS.md) holds the backend's commands and rules, and this file never repeats them.

## Code map

- `app/archive/`: the export and the import of a catalog ([ADR-0033](../../../docs/adr/0033-one-image-with-sqlite.md), [docs/architecture.md](../../../docs/architecture.md#export-and-import)).
  - `document.py`: the format, a ZIP of `catalog.json` and the photos in `photos/`. `VERSION` rises with a change that an older release could not read, and the `Literal` of `CatalogDocument.version` and `READABLE_VERSIONS` with it, so that an older archive still imports. Version 2 added the items' quantity, which a document of version 1 leaves at one, and version 3 `originalPhoto`, the photo of a blurred one as it was before. `DocumentVersion` reads the version first, so another version is refused as such.
  - `export.py`: `archive_chunks()` writes the ZIP as the response streams it, one photo at a time in memory. A photo deleted meanwhile is left out with its item's link to it.
  - `reading.py`: the checks of an uploaded archive before anything is unpacked. `open_archive()` refuses any archive with a ZIP64 end record, because zipfile would take the directory's size from it whatever the end record declares. `Archive.entry()` finds an entry by its name in the document's folder, so a name never becomes a path on the server. `read_entry()` reads only stored or deflated entries, not encrypted, up to their declared size.
  - `imports.py`: `import_catalog()`, which logs the counts, never the content or a photo's name.
    - `parse_document()` and `link_problems()` check the whole archive before any write, as a save checks its items.
    - `store_photos()` checks and encodes each photo, and each original, as `PUT /api/items/{id}/photo` does and writes it to the store before the write lock, and `delete_photos()` deletes them again when the import fails or is cancelled.
    - `write_catalog()` writes the items under new IDs, with their notes, in one transaction. A purchase date of `-1`, which the releases with an unknown date wrote, becomes the item's creation time, as the migration `a5868efe67b0` dated the catalog's own. With `replace`, `delete_items()` deletes the catalog's items in that transaction, and `import_catalog()` deletes their photos after the commit.
    - `embed_imported()` embeds the items, then their functions, after the commit.
  - `router.py`: `GET /api/catalog/export`, a streamed ZIP answered `private, no-store`, which a download's link fetches with the cookie and no client header, and `POST /api/catalog/import`, with `replace=true` in place of the catalog. The import's body is the archive itself, read only after the client header, the sign-in and the request limit, into a `TemporaryFile`, which has no name on the disk.
