"""The archive of a catalog, which *Export catalog* writes and *Import* reads (ADR-0033): a ZIP of
one JSON document, `catalog.json`, and the items' photos in `photos/`.

The document holds the version of its format, the items and the notes about the person, with the
API's field names: an item is what `PUT /api/items/{id}` takes, with its ID, its creation time and
the names of its photo's entry and of its original's, and the notes about the person are what
`PUT /api/profile` takes.
The IDs only link the items within the archive, through `storedIn` and the notes'
`relatedItemId`, since an import gives every item a new one. No vector, handle, password hash
or sign-in goes into it, and neither do the Before you buy sessions, the verdicts of the
search for replaceable things, the conversation and the usage.
"""

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.catalog.fields import MAX_SAFE_INTEGER
from app.catalog.schemas import ItemInput
from app.profile.schemas import ProfileInput
from app.schemas import StrictApiModel

# The format's version, which a change that an older release could not read raises, with the
# `Literal` of `CatalogDocument.version`. An import reads the versions in READABLE_VERSIONS and
# refuses any other. Version 2 added the items' quantity, which a document of version 1 leaves to
# its default, one. Version 3 added the original of a blurred photo, `originalPhoto`, which the
# documents before it lack (docs/adr/0044-background-blur-by-a-model-in-the-image.md).
VERSION = 3
READABLE_VERSIONS = (1, 2, 3)
# The purchase date that the releases with an unknown date wrote for one, which an import reads as
# the day the item entered its catalog
UNKNOWN_PURCHASE_DATE = -1
DOCUMENT_NAME = "catalog.json"
PHOTO_FOLDER = "photos"
MAX_ITEMS = 10_000
MAX_DOCUMENT_BYTES = 32 * 1024 * 1024
# The document, and a photo and its original per item, each with the entry that macOS adds in
# `__MACOSX/` when it packs a folder again, and the folders
MAX_ENTRIES = 2 * (2 * MAX_ITEMS + 1) + 100
MAX_PHOTO_NAME_LENGTH = 300


class ArchiveItem(ItemInput):
    """An item as the archive holds it: the body of its save, with what a new item in another
    catalog keeps."""

    id: uuid.UUID = Field(
        description="The item's ID in the catalog it came from, which `storedIn` and the notes' "
        "`relatedItemId` of the archive name. An import gives the item a new one."
    )
    creation_time: int = Field(
        ge=0,
        le=MAX_SAFE_INTEGER,
        description="Unix milliseconds, when the item entered the catalog it came from, which an "
        "import keeps, but never later than the import",
    )
    photo: str | None = Field(
        min_length=1,
        max_length=MAX_PHOTO_NAME_LENGTH,
        description="The name of the entry of the item's photo, in the folder of the document, "
        "such as `photos/<id>.jpg`, or null for an item without a photo. No two items share one.",
    )
    original_photo: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_PHOTO_NAME_LENGTH,
        description="The name of the entry of the photo as it was before its background was "
        "blurred, such as `photos/<id>-original.jpg`, while `photo` is the blurred one, or null. "
        "It needs a `photo`, and shares its entry with no photo or original. A document before "
        "version 3 has none.",
    )


class CatalogDocument(StrictApiModel):
    """`catalog.json`."""

    version: Literal[1, 2, 3]
    items: list[ArchiveItem] = Field(
        max_length=MAX_ITEMS, description="In the order the catalog numbered them"
    )
    profile: ProfileInput


class DocumentVersion(BaseModel):
    """The document's version alone, read before the rest, so that a document of another version
    is refused as such, not as a broken one. The other fields are ignored."""

    model_config = ConfigDict(strict=True)

    version: int
