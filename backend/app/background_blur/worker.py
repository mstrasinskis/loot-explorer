"""The background blur's worker, `python -m app.background_blur.worker [--log-level LEVEL]
[--log-format FORMAT] GRAPH`, which the app starts when a photo is to be blurred, with the
server's LOG_LEVEL and LOG_FORMAT (app/background_blur/service.py).

It loads IS-Net's graph into onnxruntime on the CPU, with two threads and without the memory
arena and the memory pattern, which keeps its peak low. It blurs one photo at a time, from its
standard input to its standard output (app/background_blur/protocol.py), and exits after a minute
without work, or once the app closes its input, so that its memory goes back to the system. Its
log goes to its standard error, which is the server's.

It imports onnxruntime, numpy and Pillow, and nothing of the app but its own package and
`app/log_format.py`.
"""

import argparse
import json
import logging
import os
import select
import sys
import time
from contextlib import suppress
from pathlib import Path
from typing import get_args

import onnxruntime

from app.background_blur.blur import Box, blur_photo
from app.background_blur.protocol import HEADER, message
from app.log_format import LogFormat, LogLevel, set_format

# How long the worker waits for a photo before it exits
IDLE_SECONDS = 60
THREADS = 2
REQUESTS = 0

logger = logging.getLogger("app.background_blur.worker")


def read_exactly(size: int) -> bytes | None:
    """`size` bytes of the standard input, or None when it ends before them."""
    chunks = []
    while size:
        chunk = os.read(REQUESTS, min(size, 1 << 20))
        if not chunk:
            return None
        chunks.append(chunk)
        size -= len(chunk)
    return b"".join(chunks)


def write_all(descriptor: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        view = view[os.write(descriptor, view) :]


def read_request() -> tuple[Box | None, bytes] | None:
    """The next photo with its box, or None once the app has closed the input."""
    header = read_exactly(HEADER.size)
    if header is None:
        return None
    head_size, body_size = HEADER.unpack(header)
    head = read_exactly(head_size)
    body = read_exactly(body_size)
    if head is None or body is None:
        return None
    box = json.loads(head)["box"]
    return (None if box is None else (box[0], box[1], box[2], box[3])), body


def prefer_to_be_stopped() -> None:
    """Have Linux stop this process, rather than the server, when the memory runs out. An
    unprivileged process may raise its own score."""
    with suppress(OSError):
        Path("/proc/self/oom_score_adj").write_text("1000")


def load_session(graph: Path) -> onnxruntime.InferenceSession:
    options = onnxruntime.SessionOptions()
    options.enable_cpu_mem_arena = False
    options.enable_mem_pattern = False
    options.intra_op_num_threads = THREADS
    options.inter_op_num_threads = 1
    # Only errors: the graph's dropped shapes would each log a warning.
    options.log_severity_level = 3
    return onnxruntime.InferenceSession(str(graph), options, providers=["CPUExecutionProvider"])


def serve(session: onnxruntime.InferenceSession, answers: int) -> str:
    """Blur each photo that comes, and say why it stopped: `idle` or `closed`."""
    model_input = session.get_inputs()[0]
    side = model_input.shape[2]
    output = session.get_outputs()[0].name

    def run_model(pixels):
        return session.run([output], {model_input.name: pixels})[0]

    while True:
        ready, _, _ = select.select([REQUESTS], [], [], IDLE_SECONDS)
        if not ready:
            return "idle"
        request = read_request()
        if request is None:
            return "closed"
        box, photo = request
        try:
            blurred = blur_photo(photo, box, run_model, side)
        except Exception as error:
            logger.warning("background blur failed %s", json.dumps({"error": type(error).__name__}))
            answer = message({"result": "failed", "error": type(error).__name__})
        else:
            if blurred is None:
                answer = message({"result": "nothing_found"})
            else:
                head = {
                    "result": "blurred",
                    "mode": blurred.mode,
                    "width": blurred.width,
                    "height": blurred.height,
                }
                answer = message(head, blurred.pixels)
        write_all(answers, answer)


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.background_blur.worker")
    parser.add_argument("--log-level", choices=get_args(LogLevel), default="info")
    parser.add_argument("--log-format", choices=get_args(LogFormat), default="json")
    parser.add_argument("graph", type=Path)
    args = parser.parse_args(arguments)
    logging.basicConfig(
        level=args.log_level.upper(),
        format="%(levelname)s:     %(name)s %(message)s",
        stream=sys.stderr,
    )
    for handler in logging.getLogger().handlers:
        set_format(handler, args.log_format)
    graph: Path = args.graph
    # The answers keep the standard output to themselves: anything else that the process prints
    # goes to the log.
    answers = os.dup(1)
    os.dup2(2, 1)
    prefer_to_be_stopped()
    started = time.perf_counter()
    session = load_session(graph)
    load_ms = round((time.perf_counter() - started) * 1000)
    logger.info(
        "background blur worker ready %s", json.dumps({"model": graph.stem, "load_ms": load_ms})
    )
    reason = serve(session, answers)
    logger.info("background blur worker exits %s", json.dumps({"reason": reason}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
