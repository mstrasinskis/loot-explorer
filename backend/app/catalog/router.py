import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Request, Response

from app import models
from app.catalog import service
from app.catalog.photos import PhotoStoreDep
from app.catalog.schemas import Item, ItemInput, ItemListResponse
from app.db import SessionDep, SessionmakerDep
from app.dependencies import CurrentAccount, SettingsDep, require_client_header
from app.errors import ApiError, FieldError, error_responses
from app.llm.embeddings import EmbeddingsDep
from app.search.index import embed_item
from app.uploads import ImageUpload, read_image

router = APIRouter()

ItemId = Annotated[uuid.UUID, Path(description="A UUID that the client generates")]


def _item(stored: models.Item) -> Item:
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
    """Create or replace an item with its notes. The server sets the times.

    A replace keeps the creation time, and the notes that the request repeats keep their
    creation times and sources.
    """
    problems = []
    if item.stored_in == str(id):
        message = "An item cannot hold itself"
        problems.append(FieldError(field="body.storedIn", code="stored_in_self", message=message))
    linked = {note.related_item_id for note in item.notes if note.related_item_id is not None}
    missing = await service.missing_items(session, account.id, linked - {id})
    for index, note in enumerate(item.notes):
        field = f"body.notes.{index}.relatedItemId"
        if note.related_item_id == id:
            message = "A note cannot link an item to itself"
            problems.append(FieldError(field=field, code="related_item_self", message=message))
        elif note.related_item_id in missing:
            message = "No item has this ID"
            problems.append(FieldError(field=field, code="unknown_related_item", message=message))
    if problems:
        raise ApiError(
            "invalid_request",
            "; ".join(f"{problem.field}: {problem.message}" for problem in problems),
            details=problems,
        )
    stored, created, text = await service.save_item(session, account.id, id, item, embeddings.model)
    # After the response, so that a slow or failed embedding never holds up the save
    if text is not None:
        background_tasks.add_task(embed_item, embeddings, open_session, account.id, id, text)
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
    id: ItemId, account: CurrentAccount, session: SessionDep, photos: PhotoStoreDep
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
) -> Item:
    """Replace an item's photo, stored as uploaded, and make its thumbnail.

    The item's other fields, `lastEditedTime` included, stay as they are.
    """
    data, mime_type = await read_image(image, settings.max_upload_bytes, request.state.log_fields)
    stored = await service.save_photo(session, photos, account.id, id, data, mime_type)
    if stored is None:
        raise ApiError("not_found", "No item has this ID.")
    return _item(stored)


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
    id: ItemId, account: CurrentAccount, session: SessionDep, photos: PhotoStoreDep
) -> Response:
    """An item's photo. An item without a photo gets the same 404 as a missing item."""
    photo = await service.read_photo(session, photos, account.id, id)
    if photo is None:
        raise ApiError("not_found", "No item with this ID has a photo.")
    data, mime_type = photo
    return Response(data, media_type=mime_type, headers={"Cache-Control": "private, no-store"})
