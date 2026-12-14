"""`uv run python -m app.background_blur.prepare`: the files of the background blur's model, from
IS-Net's weights: the weights in one file, and a graph of about 2.6 MB for each input of
INPUT_SIZES, which reads them (docs/adr/0044-background-blur-by-a-model-in-the-image.md).

    uv run python -m app.background_blur.prepare              # into backend/models/
    uv run python -m app.background_blur.prepare DIRECTORY
    python -m app.background_blur.prepare --weights FILE DIRECTORY    # the image's build

It downloads the weights from rembg's release, or reads the file named, and refuses them unless
their SHA-256 is WEIGHTS_SHA256. The export froze the target sizes of its 39 resizes for an input
of 1024 px: the sizes of each are a Concat of the batch and the channels, from Shape and Slice,
with a constant [k, k], which a graph of another input scales by its side over 1024.

It needs the `onnx` package, of the `models` group, which the image's build stage installs and
the image leaves out.
"""

import argparse
import hashlib
import shutil
import sys
import urllib.request
from pathlib import Path

import numpy as np
import onnx
from onnx import external_data_helper, numpy_helper

from app.background_blur.model_files import (
    EXPORTED_SIZE,
    INPUT_SIZES,
    MODEL_DIR,
    WEIGHTS_FILE,
    WEIGHTS_SHA256,
    WEIGHTS_URL,
    graph_file,
)

# The resizes of the exported graph, all of which a graph of another input scales
RESIZES = 39
# The tensors larger than this go into the weights' file, and the smaller stay in each graph.
EXTERNAL_DATA_THRESHOLD = 1024
DOWNLOAD_TIMEOUT_SECONDS = 60


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, target: Path) -> None:
    with (
        urllib.request.urlopen(url, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response,
        target.open("wb") as file,
    ):
        shutil.copyfileobj(response, file, 1 << 20)


def scale_resizes(model: onnx.ModelProto, size: int) -> None:
    """Make `model`, the graph as exported, take an input of `size` pixels: each resize's constant
    sizes scaled by `size` over EXPORTED_SIZE, the input's sides set, and the shapes that the
    export recorded for 1024 dropped, which onnxruntime infers again."""
    graph = model.graph
    producers = {output: node for node in graph.node for output in node.output}
    # The scaled sides by the name of their constant, whose name a graph gives one tensor alone
    replaced: dict[str, str] = {}
    scaled = 0
    for node in graph.node:
        if node.op_type != "Resize":
            continue
        # The inputs of a Resize: the tensor, the region of interest, the scales and the sizes
        sizes = producers[node.input[3]]
        if sizes.op_type != "Concat":
            raise ValueError(f"The sizes of {node.name} come from a {sizes.op_type}, not a Concat.")
        for index, name in enumerate(sizes.input):
            constant = producers.get(name)
            if constant is None or constant.op_type != "Constant":
                continue
            if name not in replaced:
                sides = numpy_helper.to_array(constant.attribute[0].t)
                if ((sides * size) % EXPORTED_SIZE).any():
                    raise ValueError(
                        f"{size} px does not scale the sides {sides.tolist()} of {node.name}."
                    )
                tensor = numpy_helper.from_array(
                    (sides * size // EXPORTED_SIZE).astype(np.int64), f"{name}/{size}"
                )
                graph.initializer.append(tensor)
                replaced[name] = tensor.name
            sizes.input[index] = replaced[name]
            scaled += 1
    if scaled != RESIZES:
        raise ValueError(f"The graph has {scaled} resizes with constant sizes, not {RESIZES}.")
    dims = graph.input[0].type.tensor_type.shape.dim
    dims[2].dim_value = size
    dims[3].dim_value = size
    for output in graph.output:
        output.type.tensor_type.ClearField("shape")
    del graph.value_info[:]


def write_models(weights: Path, directory: Path) -> None:
    """Write the weights' file and a graph for each input of INPUT_SIZES into `directory`, in
    place of those there. They are written in a folder of their own first, because onnx appends
    the weights to a file that exists already."""
    staging = directory / ".prepare"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    model = onnx.load(str(weights))
    # The weights, written once, after which each tensor of the model in memory holds no data,
    # only its place in the file, and a copy of the graph costs little
    external_data_helper.convert_model_to_external_data(
        model,
        all_tensors_to_one_file=True,
        location=WEIGHTS_FILE,
        size_threshold=EXTERNAL_DATA_THRESHOLD,
    )
    external_data_helper.write_external_data_tensors(model, str(staging))
    for name, size in INPUT_SIZES.items():
        graph = onnx.ModelProto()
        graph.CopyFrom(model)
        if size != EXPORTED_SIZE:
            scale_resizes(graph, size)
        onnx.save_model(graph, str(staging / graph_file(name)))
    for path in staging.iterdir():
        # onnx writes the weights for its own user alone, and the image's server runs as another.
        path.chmod(0o644)
        path.replace(directory / path.name)
    staging.rmdir()


def prepare(directory: Path, weights: Path | None) -> None:
    """The model's files in `directory`, from the weights in `weights`, or downloaded."""
    directory.mkdir(parents=True, exist_ok=True)
    download_file = directory / "isnet-general-use.onnx.download"
    try:
        if weights is None:
            print(f"Downloading IS-Net's weights, 179 MB, from {WEIGHTS_URL}")
            download(WEIGHTS_URL, download_file)
            weights = download_file
        if sha256(weights) != WEIGHTS_SHA256:
            raise SystemExit(
                f"The weights' SHA-256 is not {WEIGHTS_SHA256}: they are not the release's, and "
                "nothing was written."
            )
        write_models(weights, directory)
    finally:
        download_file.unlink(missing_ok=True)
    graphs = ", ".join(graph_file(model) for model in INPUT_SIZES)
    print(f"Wrote {WEIGHTS_FILE} and {graphs} into {directory}.")


def main(arguments: list[str]) -> None:
    parser = argparse.ArgumentParser(
        prog="python -m app.background_blur.prepare",
        description="Write the background blur's model files from IS-Net's weights.",
    )
    parser.add_argument(
        "directory",
        nargs="?",
        type=Path,
        default=MODEL_DIR,
        help="where to write them, by default backend/models/",
    )
    parser.add_argument(
        "--weights", type=Path, help="the weights' file, already downloaded, in place of a download"
    )
    options = parser.parse_args(arguments)
    prepare(options.directory, options.weights)


if __name__ == "__main__":
    main(sys.argv[1:])
