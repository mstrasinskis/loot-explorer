import uuid
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Path,
    Query,
    Request,
    Response,
    UploadFile,
)

from app.auth.dependencies import CurrentAccount, require_client_header
from app.catalog import service
from app.catalog.content import OpenItem
from app.catalog.notes import related_item_problems
from app.catalog.photos import PhotoStoreDep
from app.catalog.schemas import Item, ItemInput, ItemListResponse
from app.db import SessionDep, SessionmakerDep
from app.dependencies import SettingsDep
from app.errors import ApiError, FieldError, error_responses, invalid_request
from app.llm.embeddings import EmbeddingsDep
from app.search.functions import embed_functions
from app.search.index import embed_item
from app.uploads import ImageUpload, read_image

router = APIRouter()

ItemId = Annotated[uuid.UUID, Path(description="A UUID that the client generates")]
PhotoVersion = Annotated[
    str | None,
    Query(
        description="The item's `photoVersion`, so that a new photo has a new URL. The server "
        "does not read it."
    ),
]

OriginalUpload = Annotated[
    UploadFile | None,
    File(
        description="The photo as it was before its background was blurred, when `image` is the "
        "blurred one, kept until the blur is undone: JPEG, PNG, WebP or GIF, whose declared type "
        "is ignored. Both files together stay within the upload limit."
    ),
]

# A picture's URL changes with its photo, so the browser's own cache keeps it, and no shared
# cache does. The end of a sign-in clears that cache (app/auth/cookie.py).
PICTURE_CACHE = {"Cache-Control": "private, max-age=31536000, immutable"}


def _item(stored: OpenItem) -> Item:
    return Item.model_validate(stored, from_attributes=True)


@router.get(
    "/api/items",
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def list_items(account: CurrentAccount, session: SessionDep) -> ItemListResponse:
    """The account's items."""
    stored = await service.list_items(session, account.id)
    return ItemListResponse(items=[_item(item) for item in stored])


@router.get(
    "/api/items/{id}",
    responses=error_responses("invalid_request", "unauthorized", "forbidden", "not_found"),
    dependencies=[Depends(require_client_header)],
)
async def read_item(id: ItemId, account: CurrentAccount, session: SessionDep) -> Item:
    """One item. Another account's item gets the same 404 as a missing one."""
    stored = await service.find_item(session, account.id, id)
    if stored is None:
        raise ApiError("not_found", "No item has this ID.")
    return _item(stored)


@router.put(
    "/api/items/{id}",
    responses={
        200: {"description": "The item was replaced."},
        201: {"model": Item, "description": "The item was created."},
        **error_responses("invalid_request", "unauthorized", "forbidden"),
    },
    dependencies=[Depends(require_client_header)],
)
async def save_item(
    id: ItemId,
    item: ItemInput,
    response: Response,
    background_tasks: BackgroundTasks,
    account: CurrentAccount,
    session: SessionDep,
    open_session: SessionmakerDep,
    embeddings: EmbeddingsDep,
) -> Item:
    """Create or replace an item with its notes and its functions. The server sets the times.

    A replace keeps the creation time, and the notes and the functions that the request repeats
    keep their creation times and sources. A new function gets its embedding after the response.
    """
    problems: list[FieldError] = []
    if item.stored_in == str(id):
        message = "An item cannot hold itself"
        problems.append(FieldError(field="body.storedIn", code="stored_in_self", message=message))
    problems += await related_item_problems(session, account.id, item.notes, id)
    if problems:
        raise invalid_request(problems)
    stored, created, text = await service.save_item(session, account.id, id, item, embeddings.model)
    # After the response, so that a slow or failed embedding never holds up the save
    if text is not None:
        background_tasks.add_task(embed_item, embeddings, open_session, account.id, id, text)
    if item.functions:
        background_tasks.add_task(embed_functions, embeddings, open_session, account.id, id)
    if created:
        response.status_code = 201
    return _item(stored)


@router.delete(
    "/api/items/{id}",
    status_code=204,
    responses=error_responses("invalid_request", "unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def delete_item(
    id: ItemId,
    account: CurrentAccount,
    session: SessionDep,
    photos: PhotoStoreDep,
) -> None:
    """Delete an item with its photo, and empty the `storedIn` of the items it held.

    A missing item also gets 204.
    """
    await service.delete_item(session, photos, account.id, id)


@router.put(
    "/api/items/{id}/photo",
    responses=error_responses(
        "invalid_request",
        "unauthorized",
        "forbidden",
        "not_found",
        "unsupported_image",
        "image_too_large",
    ),
    dependencies=[Depends(require_client_header)],
)
async def save_photo(
    id: ItemId,
    image: ImageUpload,
    request: Request,
    account: CurrentAccount,
    session: SessionDep,
    settings: SettingsDep,
    photos: PhotoStoreDep,
    original: OriginalUpload = None,
) -> Item:
    """Replace an item's photo, and its original when it had one, and make its thumbnail. With
    `original`, the photo is a blurred one, and the original is kept beside it until `DELETE` on
    `/api/items/{id}/photo/background-blur` restores it.

    The item's other fields, `lastEditedTime` included, stay as they are.
    """
    log: dict[str, object] = request.state.log_fields
    data, mime_type = await read_image(image, settings.max_upload_bytes, log)
    kept = None
    if original is not None:
        original_log: dict[str, object] = {}
        kept = await read_image(original, settings.max_upload_bytes, original_log)
        log["original_image_bytes"] = original_log["image_bytes"]
    stored = await service.save_photo(
        session, photos, account.id, id, data, mime_type, original=kept
    )
    if stored is None:
        raise ApiError("not_found", "No item has this ID.")
    return _item(stored)


@router.get(
    "/api/items/{id}/thumbnail",
    response_class=Response,
    responses={
        200: {
            "description": "The thumbnail of the item's photo, a JPEG",
            "content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}},
        },
        **error_responses("invalid_request", "unauthorized", "not_found"),
    },
)
async def read_thumbnail(
    id: ItemId, account: CurrentAccount, session: SessionDep, v: PhotoVersion = None
) -> Response:
    """The thumbnail of an item's photo, which the list of items leaves out. An `<img>` loads it
    by its URL, with the sign-in's cookie and no client header, and the browser's cache keeps it.
    An item without a photo gets the same 404 as a missing item."""
    thumbnail = await service.read_thumbnail(session, account.id, id)
    if thumbnail is None:
        raise ApiError("not_found", "No item with this ID has a photo.")
    return Response(thumbnail, media_type="image/jpeg", headers=PICTURE_CACHE)


@router.get(
    "/api/items/{id}/photo",
    response_class=Response,
    responses={
        200: {
            "description": "The photo as it was uploaded, with its MIME type",
            "content": {"image/*": {"schema": {"type": "string", "format": "binary"}}},
        },
        **error_responses("invalid_request", "unauthorized", "not_found"),
    },
)
async def read_photo(
    id: ItemId,
    account: CurrentAccount,
    session: SessionDep,
    photos: PhotoStoreDep,
    v: PhotoVersion = None,
) -> Response:
    """An item's photo, which an `<img>` loads as the thumbnail is loaded. An item without a
    photo gets the same 404 as a missing item."""
    photo = await service.read_photo(session, photos, account.id, id)
    if photo is None:
        raise ApiError("not_found", "No item with this ID has a photo.")
    data, mime_type = photo
    return Response(data, media_type=mime_type, headers=PICTURE_CACHE)


@router.get(
    "/api/items/{id}/original-photo",
    response_class=Response,
    responses={
        200: {
            "description": "The photo as it was before its background was blurred, with its "
            "MIME type",
            "content": {"image/*": {"schema": {"type": "string", "format": "binary"}}},
        },
        **error_responses("invalid_request", "unauthorized", "forbidden", "not_found"),
    },
    dependencies=[Depends(require_client_header)],
)
async def read_original_photo(
    id: ItemId,
    account: CurrentAccount,
    session: SessionDep,
    photos: PhotoStoreDep,
) -> Response:
    """The original of an item's blurred photo, which the photo editor turns in place of the
    blurred one (docs/adr/0044-background-blur-by-a-model-in-the-image.md). The editor fetches it,
    so it needs the client header and no cache keeps it. An item whose photo is not blurred gets
    the same 404 as a missing item."""
    original = await service.read_original_photo(session, photos, account.id, id)
    if original is None:
        raise ApiError("not_found", "No item with this ID has a blurred photo.")
    data, mime_type = original
    return Response(data, media_type=mime_type)
