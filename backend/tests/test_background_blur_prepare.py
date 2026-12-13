"""The model files' rewrite (app/background_blur/prepare.py), on a graph built like IS-Net's export:
39 resizes whose sizes are a Concat of Slice(Shape) with a constant, scaled for each input, the
weights in one file beside the graphs, and weights of another SHA-256 refused."""

import stat
from pathlib import Path

import numpy as np
import onnx
import onnxruntime
import pytest
from onnx import TensorProto, helper, numpy_helper

from app.background_blur import prepare
from app.background_blur.model_files import WEIGHTS_FILE, WEIGHTS_SHA256

# The sides of the export's resizes, each a multiple of 16, as IS-Net's are
SIDES = [512, 256, 128, 64, 32, 16] * 6 + [512, 256, 64]
LAST_SIDE = SIDES[-1]


def exported(resizes: int = len(SIDES)) -> onnx.ModelProto:
    """A graph frozen for 1024 px as IS-Net's export is, with a second output of a tensor large
    enough to go into the weights' file."""
    nodes = []
    initializers = [
        numpy_helper.from_array(np.array([0], dtype=np.int64), "starts"),
        numpy_helper.from_array(np.array([2], dtype=np.int64), "ends"),
        numpy_helper.from_array(np.arange(512, dtype=np.float32), "weights"),
    ]
    previous = "input"
    for index, side in enumerate(SIDES[:resizes]):
        nodes += [
            helper.make_node("Shape", [previous], [f"shape_{index}"]),
            helper.make_node("Slice", [f"shape_{index}", "starts", "ends"], [f"batch_{index}"]),
            helper.make_node(
                "Constant",
                [],
                [f"sides_{index}"],
                value=numpy_helper.from_array(np.array([side, side], dtype=np.int64)),
            ),
            helper.make_node(
                "Concat", [f"batch_{index}", f"sides_{index}"], [f"sizes_{index}"], axis=0
            ),
            helper.make_node(
                "Resize", [previous, "", "", f"sizes_{index}"], [f"resized_{index}"], mode="nearest"
            ),
        ]
        previous = f"resized_{index}"
    nodes += [
        helper.make_node("Identity", [previous], ["output"]),
        helper.make_node("Identity", ["weights"], ["side_output"]),
    ]
    graph = helper.make_graph(
        nodes,
        "exported",
        [helper.make_tensor_value_info("input", TensorProto.FLOAT, [1, 3, 1024, 1024])],
        [
            helper.make_tensor_value_info(
                "output", TensorProto.FLOAT, [1, 3, LAST_SIDE, LAST_SIDE]
            ),
            helper.make_tensor_value_info("side_output", TensorProto.FLOAT, [512]),
        ],
        initializers,
    )
    return helper.make_model(graph, opset_imports=[helper.make_opsetid("", 18)])


def run(path: Path, side: int) -> list[np.ndarray]:
    session = onnxruntime.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    pixels = np.random.default_rng(0).random((1, 3, side, side), dtype=np.float32)
    return [np.asarray(output) for output in session.run(None, {"input": pixels})]


def test_the_resizes_are_scaled_for_another_input(tmp_path: Path) -> None:
    model = exported()

    prepare.scale_resizes(model, 768)

    assert [dim.dim_value for dim in model.graph.input[0].type.tensor_type.shape.dim] == [
        1,
        3,
        768,
        768,
    ]
    scaled = {tensor.name: numpy_helper.to_array(tensor) for tensor in model.graph.initializer}
    concats = [node for node in model.graph.node if node.op_type == "Concat"]
    assert [scaled[node.input[1]].tolist() for node in concats] == [
        [side * 3 // 4] * 2 for side in SIDES
    ]
    path = tmp_path / "scaled.onnx"
    onnx.save_model(model, str(path))
    output, _ = run(path, 768)
    assert output.shape == (1, 3, LAST_SIDE * 3 // 4, LAST_SIDE * 3 // 4)


def test_an_input_that_does_not_scale_a_side_is_refused() -> None:
    with pytest.raises(ValueError, match="does not scale"):
        prepare.scale_resizes(exported(), 700)


def test_a_graph_of_other_resizes_is_refused() -> None:
    with pytest.raises(ValueError, match="38 resizes"):
        prepare.scale_resizes(exported(resizes=38), 768)


def test_the_weights_go_into_one_file_that_every_graph_reads(tmp_path: Path) -> None:
    weights = tmp_path / "exported.onnx"
    onnx.save_model(exported(), str(weights))
    directory = tmp_path / "models"
    directory.mkdir()

    prepare.write_models(weights, directory)

    names = {path.name for path in directory.iterdir()}
    assert names == {WEIGHTS_FILE, "isnet-1024.onnx", "isnet-768.onnx", "isnet-640.onnx"}
    for path in directory.iterdir():
        assert stat.S_IMODE(path.stat().st_mode) == 0o644, path.name
    graph = onnx.load(str(directory / "isnet-768.onnx"), load_external_data=False)
    [stored] = [tensor for tensor in graph.graph.initializer if tensor.name == "weights"]
    assert stored.data_location == TensorProto.EXTERNAL
    assert {entry.key: entry.value for entry in stored.external_data}["location"] == WEIGHTS_FILE
    for name, side in (("isnet-1024", 1024), ("isnet-768", 768), ("isnet-640", 640)):
        output, side_output = run(directory / f"{name}.onnx", side)
        assert output.shape == (1, 3, LAST_SIDE * side // 1024, LAST_SIDE * side // 1024)
        assert side_output.tolist() == list(range(512))

    # Again, in place of the files there, and not after them
    prepare.write_models(weights, directory)

    assert {path.name for path in directory.iterdir()} == names
    assert (directory / WEIGHTS_FILE).stat().st_size == 512 * 4


def test_weights_of_another_sha256_are_refused_and_nothing_is_written(tmp_path: Path) -> None:
    weights = tmp_path / "exported.onnx"
    onnx.save_model(exported(), str(weights))
    directory = tmp_path / "models"

    with pytest.raises(SystemExit, match=WEIGHTS_SHA256):
        prepare.prepare(directory, weights)

    assert list(directory.iterdir()) == []


def test_a_download_of_other_weights_is_refused_and_deleted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    downloads = []

    def download(url: str, target: Path) -> None:
        downloads.append(url)
        target.write_bytes(b"not the weights")

    monkeypatch.setattr(prepare, "download", download)
    directory = tmp_path / "models"

    with pytest.raises(SystemExit, match="nothing was written"):
        prepare.prepare(directory, None)

    assert downloads == [prepare.WEIGHTS_URL]
    assert list(directory.iterdir()) == []
