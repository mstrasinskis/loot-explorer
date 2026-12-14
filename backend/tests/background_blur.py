"""A stand-in of IS-Net for the tests of the background blur, the worker's commands, and photos
for them. The stand-in's output is its input's brightest channel, so the bright things of a dark
photo are what it finds, each whole, and a photo of one colour holds nothing."""

import sys
from pathlib import Path

import onnx
from onnx import TensorProto, helper
from PIL import Image, ImageDraw

from app.background_blur.model_files import WEIGHTS_FILE, BackgroundBlurModel, graph_file

# The stand-in's input, small, so that it runs in a moment
SIDE = 64
# A photo of the tests: two striped things on black, whose stripes a blur turns grey
PHOTO_SIZE = (200, 200)
LEFT_THING = (20, 70, 80, 130)
RIGHT_THING = (120, 70, 180, 130)
# The left thing's box, `[ymin, xmin, ymax, xmax]` from 0 to 1000
LEFT_BOX = (350.0, 100.0, 650.0, 400.0)


def write_model_files(directory: Path, model: BackgroundBlurModel = "isnet-768") -> Path:
    """The model's files as the app looks for them, in `directory`: the stand-in under the
    graph's name of `model`, and an empty weights' file, which it does not read."""
    directory.mkdir(parents=True, exist_ok=True)
    pixels = helper.make_tensor_value_info("input", TensorProto.FLOAT, [1, 3, SIDE, SIDE])
    brightest = helper.make_tensor_value_info("output", TensorProto.FLOAT, [1, 1, SIDE, SIDE])
    channels = helper.make_tensor("channels", TensorProto.INT64, [1], [1])
    reduce = helper.make_node("ReduceMax", ["input", "channels"], ["output"], keepdims=1)
    graph = helper.make_graph([reduce], "brightest", [pixels], [brightest], [channels])
    onnx.save_model(
        helper.make_model(graph, opset_imports=[helper.make_opsetid("", 18)]),
        str(directory / graph_file(model)),
    )
    (directory / WEIGHTS_FILE).write_bytes(b"")
    return directory


def worker_command(*, idle_seconds: float | None = None, before: str = "") -> list[str]:
    """The worker run from the backend's folder, as the app runs it, which waits `idle_seconds`
    for a photo in place of a minute, after the Python of `before`."""
    lines = ["import sys", "from app.background_blur import worker", before]
    if idle_seconds is not None:
        lines.append(f"worker.IDLE_SECONDS = {idle_seconds}")
    lines.append("sys.exit(worker.main(sys.argv[1:]))")
    return [sys.executable, "-c", "\n".join(lines)]


def program(code: str) -> list[str]:
    """A worker that runs `code` in place of the worker's."""
    return [sys.executable, "-c", code]


def striped(
    size: tuple[int, int], *things: tuple[int, int, int, int], mode: str = "RGB"
) -> Image.Image:
    """A black photo of `size` with a thing in each of `things`, `(left, top, right, bottom)`, in
    white and red stripes two pixels wide."""
    image = Image.new(mode, size, "black")
    draw = ImageDraw.Draw(image)
    for left, top, right, bottom in things:
        for x in range(left, right):
            colour = "white" if (x - left) // 2 % 2 == 0 else "red"
            draw.line((x, top, x, bottom - 1), fill=colour)
    return image


def two_things(mode: str = "RGB") -> Image.Image:
    return striped(PHOTO_SIZE, LEFT_THING, RIGHT_THING, mode=mode)


def middle(thing: tuple[int, int, int, int]) -> tuple[int, int]:
    left, top, right, bottom = thing
    return (left + right) // 2, (top + bottom) // 2
