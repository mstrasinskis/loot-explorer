"""What the worker does with a photo (app/background_blur/blur.py), with a stand-in of the model in
numpy: the model's input, the item's mask, the cut to the box, nothing found, the blur, and what
a photo keeps of its own."""

import io

import numpy as np
from PIL import ExifTags, Image

from app.background_blur.blur import BACKGROUND_LIGHTEN, Box, blur_photo, model_input
from tests.background_blur import (
    LEFT_BOX,
    LEFT_THING,
    PHOTO_SIZE,
    RIGHT_THING,
    SIDE,
    middle,
    striped,
    two_things,
)
from tests.photos import encode

CORNER = (2, 2)
# Black, BACKGROUND_LIGHTEN of the way to white, which Pillow's blend rounds down
LIGHTENED_BLACK = int(255 * BACKGROUND_LIGHTEN)


def brightest(pixels: np.ndarray) -> np.ndarray:
    """The stand-in of the model: its input's brightest channel, so the bright things are found,
    each whole."""
    return pixels.max(axis=1, keepdims=True)


def blurred(photo: Image.Image, box: Box | None = None) -> Image.Image:
    result = blur_photo(encode(photo, "PNG"), box, brightest, SIDE)
    assert result is not None
    return result.image()


def test_the_model_takes_the_photo_as_rembg_prepares_it() -> None:
    pixels = model_input(two_things(), SIDE)

    assert pixels.shape == (1, 3, SIDE, SIDE)
    assert pixels.dtype == np.float32
    assert (float(pixels.min()), float(pixels.max())) == (-0.5, 0.5)


def test_the_things_stay_sharp_and_the_rest_is_blurred_and_lightened() -> None:
    photo = two_things()

    result = blurred(photo)

    assert (result.mode, result.size) == ("RGB", PHOTO_SIZE)
    for thing in (LEFT_THING, RIGHT_THING):
        assert result.getpixel(middle(thing)) == photo.getpixel(middle(thing))
    assert result.getpixel(CORNER) == (LIGHTENED_BLACK,) * 3


def test_a_box_keeps_only_what_it_holds_sharp() -> None:
    photo = two_things()

    result = blurred(photo, LEFT_BOX)

    assert result.getpixel(middle(LEFT_THING)) == photo.getpixel(middle(LEFT_THING))
    # The stripes of the thing beside it run together.
    pixel = result.getpixel(middle(RIGHT_THING))
    assert isinstance(pixel, tuple)
    red, green, blue = pixel
    assert red > 200 and 80 < green < 200 and 80 < blue < 200


def test_a_photo_of_one_colour_holds_nothing() -> None:
    photo = encode(Image.new("RGB", PHOTO_SIZE, "teal"), "PNG")

    assert blur_photo(photo, None, brightest, SIDE) is None


def test_a_box_where_the_model_found_nothing_holds_nothing() -> None:
    photo = encode(two_things(), "PNG")

    assert blur_photo(photo, (0.0, 0.0, 200.0, 200.0), brightest, SIDE) is None


def test_a_photo_with_transparency_keeps_its_alpha() -> None:
    photo = two_things("RGBA")
    photo.putalpha(Image.linear_gradient("L").resize(PHOTO_SIZE))

    result = blurred(photo)

    assert result.mode == "RGBA"
    assert result.getchannel("A").tobytes() == photo.getchannel("A").tobytes()


def test_a_photo_is_blurred_upright_as_its_exif_says() -> None:
    photo = striped((200, 100), (70, 20, 130, 80))
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = 6
    data = encode(photo, "PNG", exif=exif)

    result = blur_photo(data, None, brightest, SIDE)

    assert result is not None
    assert result.image().size == (100, 200)
    upright = Image.open(io.BytesIO(encode(photo.transpose(Image.Transpose.ROTATE_270), "PNG")))
    assert result.image().getpixel((50, 100)) == upright.getpixel((50, 100))
