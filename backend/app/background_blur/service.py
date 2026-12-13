"""The background blur as the app reaches it (docs/adr/0044-background-blur-by-a-model-in-the-
image.md): one worker process, which the first photo starts and which exits after a minute
without work (app/background_blur/worker.py), blurring one photo at a time while the others wait
their turn.

The worker is started with the server's interpreter from the backend's folder, so that it runs as
the server's user, and its log lines go to the server's log.
"""

import asyncio
import json
import logging
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

from fastapi import Depends, Request

from app.background_blur.blur import Blurred, Box
from app.background_blur.model_files import (
    MODEL_DIR,
    WEIGHTS_FILE,
    BackgroundBlurModel,
    graph_file,
)
from app.background_blur.protocol import HEADER, message
from app.config import BACKEND_DIR
from app.disconnect import ClientLeft
from app.errors import ApiError

WORKER = (sys.executable, "-m", "app.background_blur.worker")
# How long a photo may take, the worker's start included, before the worker is stopped: about a
# second or two on two cores, and the start less than one
TIMEOUT_SECONDS = 60
# How long the worker has to exit once its input is closed, before it is killed
EXIT_SECONDS = 5

logger = logging.getLogger(__name__)


class WorkerGone(Exception):
    """The worker's pipes closed before its answer."""


class BlurFailed(RuntimeError):
    """The worker could not blur the photo, ended before its answer, or took too long."""


class BackgroundBlur:
    """The worker of BACKGROUND_BLUR_MODEL, started when a photo comes and gone after a minute
    without one. `worker` is the command that runs it, with the graph's path after it."""

    def __init__(
        self,
        model: BackgroundBlurModel,
        model_dir: Path = MODEL_DIR,
        worker: Sequence[str] = WORKER,
    ) -> None:
        self.model = model
        self._model_dir = model_dir
        self._worker = list(worker)
        self._turn = asyncio.Lock()
        self._process: asyncio.subprocess.Process | None = None

    @property
    def offered(self) -> bool:
        return self.model != "off"

    def check_offered(self) -> None:
        """404 on an instance whose BACKGROUND_BLUR_MODEL is off."""
        if not self.offered:
            raise ApiError("not_found", "This instance blurs no backgrounds: the setting is off.")

    async def blur(
        self, photo: bytes, box: Box | None, client_left: asyncio.Event | None = None
    ) -> Blurred | None:
        """The pixels of `photo`, upright and without metadata, with its background blurred, or
        None when the model found no item on it, or in `box`. A photo whose client has left by
        its turn raises ClientLeft, and is not blurred.

        Raises 404 when the setting is off, 503 `not_configured` when the model's files are
        missing, and BlurFailed when the worker fails, ends before its answer or takes longer
        than TIMEOUT_SECONDS."""
        self.check_offered()
        graph = self._model_dir / graph_file(self.model)
        if not graph.is_file() or not (self._model_dir / WEIGHTS_FILE).is_file():
            raise ApiError(
                "not_configured",
                "The background blur's model files are missing: "
                "`uv run python -m app.background_blur.prepare` writes them.",
            )
        request = message({"box": None if box is None else list(box)}, photo)
        async with self._turn:
            if client_left is not None and client_left.is_set():
                raise ClientLeft
            try:
                return await asyncio.wait_for(self._run(graph, request), TIMEOUT_SECONDS)
            except BlurFailed:
                raise
            except TimeoutError:
                await self._kill()
                raise BlurFailed(
                    f"The background blur took longer than {TIMEOUT_SECONDS} seconds."
                ) from None
            except BaseException:
                # A run cut short leaves the pipes out of step, so its worker goes.
                await self._kill()
                raise

    async def _run(self, graph: Path, request: bytes) -> Blurred | None:
        for attempt in range(2):
            process = await self._started(graph)
            try:
                return await self._exchange(process, request)
            except WorkerGone:
                status = await process.wait()
                self._process = None
                # A worker that exited for want of work as the photo came, which another takes
                if status == 0 and attempt == 0:
                    continue
                logger.warning("background blur worker ended %s", json.dumps({"status": status}))
                raise BlurFailed(
                    f"The background blur's worker ended with {status} before its answer."
                ) from None
        raise AssertionError("unreachable")

    async def _started(self, graph: Path) -> asyncio.subprocess.Process:
        if self._process is not None and self._process.returncode is None:
            return self._process
        self._process = await asyncio.create_subprocess_exec(
            *self._worker,
            str(graph),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            cwd=BACKEND_DIR,
        )
        return self._process

    async def _exchange(
        self, process: asyncio.subprocess.Process, request: bytes
    ) -> Blurred | None:
        assert process.stdin is not None and process.stdout is not None
        try:
            process.stdin.write(request)
            await process.stdin.drain()
            head_size, body_size = HEADER.unpack(await process.stdout.readexactly(HEADER.size))
            head = json.loads(await process.stdout.readexactly(head_size))
            body = await process.stdout.readexactly(body_size)
        except (BrokenPipeError, ConnectionResetError, asyncio.IncompleteReadError):
            raise WorkerGone from None
        if head["result"] == "blurred":
            return Blurred(head["mode"], head["width"], head["height"], body)
        if head["result"] == "nothing_found":
            return None
        raise BlurFailed(f"The background blur's worker failed on the photo: {head['error']}.")

    async def _kill(self) -> None:
        process, self._process = self._process, None
        if process is not None and process.returncode is None:
            process.kill()
            await process.wait()

    async def close(self) -> None:
        """Let the worker exit, at the server's end: its input closes, and it is killed if it
        has not exited within EXIT_SECONDS."""
        process, self._process = self._process, None
        if process is None or process.returncode is not None:
            return
        assert process.stdin is not None
        process.stdin.close()
        try:
            await asyncio.wait_for(process.wait(), EXIT_SECONDS)
        except TimeoutError:
            process.kill()
            await process.wait()


def get_background_blur(request: Request) -> BackgroundBlur:
    """The background blur that the lifespan in `app/main.py` built."""
    return request.app.state.background_blur


BackgroundBlurDep = Annotated[BackgroundBlur, Depends(get_background_blur)]
