import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Request, Response

from app.auth.dependencies import AccountKey, CurrentAccount, require_client_header
from app.catalog import service
from app.catalog.content import OpenItem
from app.catalog.notes import related_item_problems
from app.catalog.photo_deletions import delete_queued_photos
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

# The browser's HTTP cache keeps no picture: the client keeps them in a store of its own, which
# signing out empties (ADR-0029).
PRIVATE_NO_STORE = {"Cache-Control": "private, no-store"}


def _item(stored: OpenItem) -> Item:
    return Item.model_validate(stored, from_attributes=True)


@router.get(
    "/api/items",
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def list_items(
    account: CurrentAccount, key: AccountKey, session: SessionDep
) -> ItemListResponse:
    """The account's items."""
    stored = await service.list_items(session, key, account.id)
    return ItemListResponse(items=[_item(item) for item in stored])


@router.get(
    "/api/items/{id}",
    responses=error_responses("invalid_request", "unauthorized", "forbidden", "not_found"),
    dependencies=[Depends(require_client_header)],
)
async def read_item(
    id: ItemId, account: CurrentAccount, key: AccountKey, session: SessionDep
) -> Item:
    """One item. Another account's item gets the same 404 as a missing one."""
    stored = await service.find_item(session, key, account.id, id)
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
    key: AccountKey,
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
    stored, created, text = await service.save_item(
        session, key, account.id, id, item, embeddings.model
    )
    # After the response, so that a slow or failed embedding never holds up the save
    if text is not None:
        background_tasks.add_task(embed_item, embeddings, open_session, key, account.id, id, text)
    if item.functions:
        background_tasks.add_task(embed_functions, embeddings, open_session, key, account.id, id)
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
    background_tasks: BackgroundTasks,
    open_session: SessionmakerDep,
) -> None:
    """Delete an item with its photo, and empty the `storedIn` of the items it held.

    A missing item also gets 204.
    """
    await service.delete_item(session, account.id, id)
    background_tasks.add_task(delete_queued_photos, open_session, photos, account.id)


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
    key: AccountKey,
    session: SessionDep,
    settings: SettingsDep,
    photos: PhotoStoreDep,
    background_tasks: BackgroundTasks,
    open_session: SessionmakerDep,
) -> Item:
    """Replace an item's photo, stored as uploaded, and make its thumbnail.

    The item's other fields, `lastEditedTime` included, stay as they are.
    """
    data, mime_type = await read_image(image, settings.max_upload_bytes, request.state.log_fields)
    stored = await service.save_photo(session, photos, key, account.id, id, data, mime_type)
    if stored is None:
        raise ApiError("not_found", "No item has this ID.")
    # The photo it replaced
    background_tasks.add_task(delete_queued_photos, open_session, photos, account.id)
    return _item(stored)


@router.get(
    "/api/items/{id}/thumbnail",
    response_class=Response,
    responses={
        200: {
            "description": "The thumbnail of the item's photo, a JPEG",
            "content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}},
        },
        **error_responses("invalid_request", "unauthorized", "forbidden", "not_found"),
    },
    dependencies=[Depends(require_client_header)],
)
async def read_thumbnail(
    id: ItemId, account: CurrentAccount, key: AccountKey, session: SessionDep
) -> Response:
    """The thumbnail of an item's photo, which the list of items leaves out. The client keeps it
    under the item's `photoVersion`. An item without a photo gets the same 404 as a missing
    item."""
    thumbnail = await service.read_thumbnail(session, key, account.id, id)
    if thumbnail is None:
        raise ApiError("not_found", "No item with this ID has a photo.")
    return Response(thumbnail, media_type="image/jpeg", headers=PRIVATE_NO_STORE)


@router.get(
    "/api/items/{id}/photo",
    response_class=Response,
    responses={
        200: {
            "description": "The photo as it was uploaded, with its MIME type",
            "content": {"image/*": {"schema": {"type": "string", "format": "binary"}}},
        },
        **error_responses("invalid_request", "unauthorized", "forbidden", "not_found"),
    },
    dependencies=[Depends(require_client_header)],
)
async def read_photo(
    id: ItemId,
    account: CurrentAccount,
    key: AccountKey,
    session: SessionDep,
    photos: PhotoStoreDep,
) -> Response:
    """An item's photo. The client keeps it under the item's `photoVersion`. An item without a
    photo gets the same 404 as a missing item."""
    photo = await service.read_photo(session, photos, key, account.id, id)
    if photo is None:
        raise ApiError("not_found", "No item with this ID has a photo.")
    data, mime_type = photo
    return Response(data, media_type=mime_type, headers=PRIVATE_NO_STORE)
