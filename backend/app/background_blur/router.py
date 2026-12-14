"""The routes of the background blur (docs/adr/0044-background-blur-by-a-model-in-the-image.md):
a photo blurred and given back, for the capture review, which keeps the original beside it until
the item is saved, and an item's photo blurred and restored in place."""

import time
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request, Response
from PIL import Image

from app.auth.dependencies import CurrentAccount, current_account, require_client_header
from app.background_blur.blur import Box
from app.background_blur.service import BackgroundBlur, BackgroundBlurDep
from app.catalog import service
from app.catalog.photos import PhotoStoreDep, photo_type, prepare_blurred, prepare_photo
from app.catalog.router import ItemId
from app.catalog.schemas import Item
from app.db import SessionDep
from app.dependencies import SettingsDep
from app.disconnect import watching_the_client
from app.errors import ApiError, FieldError, error_responses, invalid_request
from app.uploads import ImageUpload, read_image

router = APIRouter()

BoxField = Annotated[
    list[float] | None,
    Form(
        description="The item's box on the photo, `[ymin, xmin, ymax, xmax]` from 0 to 1000, "
        "as four fields of this name. Only what the model finds inside it stays sharp, so a "
        "neighbour beside the item is blurred too. Without it, whatever the model takes for the "
        "photo's subject stays sharp."
    ),
]

_NO_PHOTO = "No item with this ID has a photo."


def _box(values: list[float] | None) -> Box | None:
    if values is None:
        return None
    if len(values) == 4:
        ymin, xmin, ymax, xmax = values
        if 0 <= ymin < ymax <= 1000 and 0 <= xmin < xmax <= 1000:
            return ymin, xmin, ymax, xmax
    message = (
        "The box is four numbers from 0 to 1000, ymin, xmin, ymax and xmax, each min below its max."
    )
    raise invalid_request([FieldError(field="body.box", code="invalid_box", message=message)])


async def _blurred(
    background_blur: BackgroundBlur, photo: bytes, box: Box | None, request: Request
) -> Image.Image:
    """The photo with its background blurred, or 422 `nothing_found`. The time goes into the
    request log."""
    log: dict[str, object] = request.state.log_fields
    started = time.perf_counter()
    async with watching_the_client(request) as client_left:
        blurred = await background_blur.blur(photo, box, client_left)
    log["blur_ms"] = round((time.perf_counter() - started) * 1000)
    if blurred is None:
        raise ApiError("nothing_found", "The model found no item on the photo.")
    return blurred.image()


@router.post(
    "/api/background-blur",
    response_class=Response,
    responses={
        200: {
            "description": "The photo with its background blurred, in its own type, upright and "
            "with no metadata but its colour profile",
            "content": {"image/*": {"schema": {"type": "string", "format": "binary"}}},
        },
        **error_responses(
            "invalid_request",
            "unauthorized",
            "forbidden",
            "not_found",
            "unsupported_image",
            "image_too_large",
            "nothing_found",
            "out_of_memory",
            "not_configured",
        ),
    },
    dependencies=[Depends(require_client_header), Depends(current_account)],
)
async def blur_photo(
    image: ImageUpload,
    request: Request,
    settings: SettingsDep,
    background_blur: BackgroundBlurDep,
    box: BoxField = None,
) -> Response:
    """Blur the background of a photo that no item has yet, an item's square of the capture
    review, and give it back. Nothing stores either photo: the review keeps both, and sends both
    when it saves the item.

    The photos wait their turn, one at a time, and one whose client left by its turn is not
    blurred. An instance whose `BACKGROUND_BLUR_MODEL` is `off` answers 404.
    """
    background_blur.check_offered()
    item_box = _box(box)
    data, mime_type = await read_image(image, settings.max_upload_bytes, request.state.log_fields)
    # Upright and checked before the worker decodes it
    prepared = await prepare_photo(data, mime_type)
    blurred = await _blurred(background_blur, prepared.data, item_box, request)
    result = await prepare_blurred(prepared.data, mime_type, blurred)
    return Response(result.data, media_type=mime_type)


@router.post(
    "/api/items/{id}/photo/background-blur",
    responses=error_responses(
        "invalid_request",
        "unauthorized",
        "forbidden",
        "not_found",
        "nothing_found",
        "out_of_memory",
        "not_configured",
    ),
    dependencies=[Depends(require_client_header)],
)
async def blur_item_photo(
    id: ItemId,
    request: Request,
    account: CurrentAccount,
    session: SessionDep,
    photos: PhotoStoreDep,
    background_blur: BackgroundBlurDep,
) -> Item:
    """Blur the background of an item's photo, and keep the photo as it was, as its original,
    until `DELETE` restores it. A photo already blurred stays as it is, and so does one that was
    replaced while the blur ran. The item's other fields, `lastEditedTime` included, stay as they
    are.

    An instance whose `BACKGROUND_BLUR_MODEL` is `off` answers 404, and so does an item without a
    photo.
    """
    background_blur.check_offered()
    stored = await service.find_item(session, account.id, id)
    # No transaction stays open while the photo is blurred.
    await session.commit()
    if stored is None or stored.photo_file is None:
        raise ApiError("not_found", _NO_PHOTO)
    if stored.original_photo_file is not None:
        return Item.model_validate(stored, from_attributes=True)
    photo = await photos.read(account.id, stored.photo_file)
    blurred = await _blurred(background_blur, photo, None, request)
    prepared = await prepare_blurred(photo, photo_type(stored.photo_file), blurred)
    saved = await service.set_blurred_photo(
        session, photos, account.id, id, stored.photo_file, prepared
    )
    if saved is None:
        raise ApiError("not_found", _NO_PHOTO)
    return Item.model_validate(saved, from_attributes=True)


@router.delete(
    "/api/items/{id}/photo/background-blur",
    responses=error_responses("invalid_request", "unauthorized", "forbidden", "not_found"),
    dependencies=[Depends(require_client_header)],
)
async def restore_item_photo(
    id: ItemId,
    account: CurrentAccount,
    session: SessionDep,
    photos: PhotoStoreDep,
    background_blur: BackgroundBlurDep,
) -> Item:
    """Put an item's photo back as it was before its background was blurred, and delete the
    blurred one. A photo that is not blurred stays as it is. The item's other fields stay as they
    are.

    An instance whose `BACKGROUND_BLUR_MODEL` is `off` answers 404, and so does an item without a
    photo.
    """
    background_blur.check_offered()
    saved = await service.restore_original_photo(session, photos, account.id, id)
    if saved is None:
        raise ApiError("not_found", _NO_PHOTO)
    return Item.model_validate(saved, from_attributes=True)
