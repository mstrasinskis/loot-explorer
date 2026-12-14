"""What the worker does with a photo (docs/adr/0044-background-blur-by-a-model-in-the-image.md):
the item's mask from IS-Net, cut to the item's box when the photo comes with one, then everything
outside it blurred and slightly lightened, with a feathered edge.

The input is a photo as the store keeps it, upright and of the app's limits, and the output its
pixels, which the app encodes as it encodes a photo (app/catalog/photos.py). It imports only
numpy and Pillow: the worker runs the model, and the tests a stand-in of it.
"""

import io
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

# The item's box within the photo: [ymin, xmin, ymax, xmax] on a 0-1000 scale, as recognition's
# box_2d
type Box = tuple[float, float, float, float]
# The model: its input, (1, 3, side, side), to its first output, (1, 1, side, side)
type RunModel = Callable[[np.ndarray], np.ndarray]

# The share of the box, or of the photo without one, that the mask must cover, under which the
# model found no item. IS-Net covers a fifth of the box or more where it finds the item, and
# under a hundredth where it finds nothing, as on beige shorts on a light floor.
MIN_COVERAGE = 0.02
# The cut to the box: the box widened by this share of the photo's longer side, and its edge
# softened by a blur of this share
BOX_MARGIN = 0.03
BOX_SOFTNESS = 0.015
# The mask's edge: grown by a pixel, then feathered by this share of the longer side
EDGE_FEATHER = 0.006
# The background: blurred by this share of the longer side, then this much of the way to white
BACKGROUND_BLUR = 0.035
BACKGROUND_LIGHTEN = 0.12


@dataclass(frozen=True)
class Blurred:
    """A photo with its background blurred, as raw pixels."""

    mode: str
    width: int
    height: int
    pixels: bytes

    def image(self) -> Image.Image:
        return Image.frombytes(self.mode, (self.width, self.height), self.pixels)


def model_input(image: Image.Image, side: int) -> np.ndarray:
    """The model's input, as rembg's `dis_general_use` prepares it: the photo in RGB resized to
    `side` by `side` with LANCZOS, divided by its brightest value, less 0.5."""
    pixels = np.asarray(image.resize((side, side), Image.Resampling.LANCZOS), dtype=np.float32)
    pixels = pixels / max(float(pixels.max()), 1e-6) - 0.5
    return pixels.transpose(2, 0, 1)[np.newaxis]


def item_mask(output: np.ndarray, size: tuple[int, int]) -> Image.Image:
    """The model's first output, stretched to 0 to 1 by its own range, as an 8-bit mask of the
    photo's `size`."""
    prediction = output[0, 0]
    low, high = float(prediction.min()), float(prediction.max())
    prediction = (prediction - low) / max(high - low, 1e-6)
    mask = Image.fromarray((prediction * 255).astype(np.uint8), "L")
    return mask.resize(size, Image.Resampling.LANCZOS)


def box_mask(size: tuple[int, int], box: Box) -> Image.Image:
    """The item's box as a mask of the photo's `size`: white within the box and a margin around
    it, with a soft edge."""
    width, height = size
    side = max(width, height)
    margin = side * BOX_MARGIN
    ymin, xmin, ymax, xmax = box
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rectangle(
        (
            xmin * width / 1000 - margin,
            ymin * height / 1000 - margin,
            xmax * width / 1000 + margin,
            ymax * height / 1000 + margin,
        ),
        fill=255,
    )
    return mask.filter(ImageFilter.GaussianBlur(side * BOX_SOFTNESS))


def coverage(mask: Image.Image, box: Box | None) -> float:
    """The share of the box, or of the whole photo without one, where the mask holds the item."""
    held = np.asarray(mask) > 127
    if box is not None:
        height, width = held.shape
        ymin, xmin, ymax, xmax = box
        held = held[
            round(ymin * height / 1000) : round(ymax * height / 1000),
            round(xmin * width / 1000) : round(xmax * width / 1000),
        ]
    return float(held.mean()) if held.size else 0.0


def blur_background(image: Image.Image, mask: Image.Image) -> Image.Image:
    """`image`, in RGB, sharp where `mask` holds the item and blurred and lightened elsewhere,
    with a feathered edge between the two."""
    side = max(image.size)
    edge = mask.filter(ImageFilter.MaxFilter(3)).filter(
        ImageFilter.GaussianBlur(max(1.0, side * EDGE_FEATHER))
    )
    background = image.filter(ImageFilter.GaussianBlur(side * BACKGROUND_BLUR))
    background = Image.blend(
        background, Image.new("RGB", image.size, (255, 255, 255)), BACKGROUND_LIGHTEN
    )
    return Image.composite(image, background, edge)


def blur_photo(photo: bytes, box: Box | None, run_model: RunModel, side: int) -> Blurred | None:
    """The photo's pixels with the background blurred, or None when the model found no item on
    it, or in its box. A photo with transparency keeps its alpha as it was."""
    # A photo stored before the store made photos upright may still carry its orientation.
    image = ImageOps.exif_transpose(Image.open(io.BytesIO(photo)))
    rgb = image.convert("RGB")
    mask = item_mask(run_model(model_input(rgb, side)), rgb.size)
    if box is not None:
        mask = ImageChops.multiply(mask, box_mask(rgb.size, box))
    if coverage(mask, box) < MIN_COVERAGE:
        return None
    blurred = blur_background(rgb, mask)
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        blurred.putalpha(image.convert("RGBA").getchannel("A"))
    return Blurred(blurred.mode, blurred.width, blurred.height, blurred.tobytes())
