import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response

from app import models
from app.catalog import service
from app.catalog.schemas import Item, ItemInput, ItemListResponse
from app.db import SessionDep
from app.dependencies import CurrentAccount, require_client_header
from app.errors import ApiError, error_responses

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
    id: ItemId, item: ItemInput, response: Response, account: CurrentAccount, session: SessionDep
) -> Item:
    """Create or replace an item. The server sets the times and normalizes the fields.

    A replace keeps the creation time and the detected snapshot.
    """
    stored, created = await service.save_item(session, account.id, id, item)
    if created:
        response.status_code = 201
    return _item(stored)


@router.delete(
    "/api/items/{id}",
    status_code=204,
    responses=error_responses("invalid_request", "unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def delete_item(id: ItemId, account: CurrentAccount, session: SessionDep) -> None:
    """Delete an item, and empty the `storedIn` of the items it held.

    A missing item also gets 204.
    """
    await service.delete_item(session, account.id, id)
