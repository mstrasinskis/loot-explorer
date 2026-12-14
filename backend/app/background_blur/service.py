"""The background blur as the app reaches it (docs/adr/0044-background-blur-by-a-model-in-the-
image.md): one worker process, which the first photo starts and which exits after a minute
without work (app/background_blur/worker.py), blurring one photo at a time while the others wait
their turn.

The worker is started with the server's interpreter from the backend's folder, so that it runs as
the server's user, and its log lines go to the server's log. A worker that the system stops, or
that runs when the whole server stops, is a stop, which the log says and the health check counts
(app/background_blur/stops.py).
"""

import asyncio
import json
import signal
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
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
from app.background_blur.stops import (
    Stop,
    log_stop,
    recorded_stops,
    stopped_with_the_server,
    worker_ended,
    worker_started,
    worker_stopped,
)
from app.config import BACKEND_DIR
from app.db import SessionFactory
from app.disconnect import ClientLeft
from app.errors import ApiError

WORKER = (sys.executable, "-m", "app.background_blur.worker")
# How long a photo may take, the worker's start included, before the worker is stopped: about a
# second or two on two cores, and the start less than one
TIMEOUT_SECONDS = 60
# How long the worker has to exit once its input is closed, before it is killed
EXIT_SECONDS = 5


class WorkerGone(Exception):
    """The worker's pipes closed before its answer."""


class BlurFailed(RuntimeError):
    """The worker could not blur the photo, ended before its answer, or took too long."""


class BackgroundBlur:
    """The worker of BACKGROUND_BLUR_MODEL, started when a photo comes and gone after a minute
    without one. `worker` is the command that runs it, with the graph's path after it.

    `stop_count` and `last_stop` are the stops of its workers, for the health check: those of
    this server's run, and once `keep_record()` has opened the record, those before it."""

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
        self._open_session: SessionFactory | None = None
        # The task that records the end of `_process`, and every such task that runs
        self._watching: asyncio.Task[None] | None = None
        self._watchers: set[asyncio.Task[None]] = set()
        # The workers that this server stops itself, whose end is no stop
        self._stopped_here: set[asyncio.subprocess.Process] = set()
        self.stop_count = 0
        self.last_stop: Stop | None = None

    @property
    def offered(self) -> bool:
        return self.model != "off"

    async def keep_record(self, open_session: SessionFactory) -> None:
        """Record the workers in the database from here on, at the server's start, before the
        first photo. Each worker that still ran when the server last stopped becomes a stop,
        which the log says, and the stops recorded so far are counted."""
        self._open_session = open_session
        for stop in await stopped_with_the_server(open_session):
            log_stop(stop)
        self.stop_count, self.last_stop = await recorded_stops(open_session)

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
        missing, 503 `out_of_memory` when the system stops the worker with SIGKILL, as Linux does
        when the memory runs out, and BlurFailed when the worker fails, ends otherwise before its
        answer or takes longer than TIMEOUT_SECONDS."""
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
            except (BlurFailed, ApiError):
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
                await self._ended()
                # A worker that exited for want of work as the photo came, which another takes
                if status == 0 and attempt == 0:
                    continue
                if status == -signal.SIGKILL:
                    raise ApiError(
                        "out_of_memory",
                        "The system stopped the background blur's worker with SIGKILL, as Linux "
                        "does when the memory runs out.",
                    ) from None
                raise BlurFailed(
                    f"The background blur's worker ended with {status} before its answer."
                ) from None
        raise AssertionError("unreachable")

    async def _started(self, graph: Path) -> asyncio.subprocess.Process:
        if self._process is not None and self._process.returncode is None:
            return self._process
        process = await asyncio.create_subprocess_exec(
            *self._worker,
            str(graph),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            cwd=BACKEND_DIR,
        )
        self._process = process
        self._watching = asyncio.create_task(self._watch(process))
        self._watchers.add(self._watching)
        self._watching.add_done_callback(self._watchers.discard)
        return process

    async def _watch(self, process: asyncio.subprocess.Process) -> None:
        """The record of a worker from its start to its end. Nothing stays of a worker that ends
        as it should, idle, at the server's end or stopped by this server, while one that the
        system stops, or that fails, is a stop."""
        open_session = self._open_session
        row = None if open_session is None else await worker_started(open_session, self.model)
        status = await process.wait()
        stopped_here = process in self._stopped_here
        self._stopped_here.discard(process)
        if status == 0 or stopped_here:
            if open_session is not None and row is not None:
                await worker_ended(open_session, row)
            return
        stop = Stop(datetime.now(UTC), self.model, status)
        self.stop_count += 1
        self.last_stop = stop
        log_stop(stop)
        if open_session is not None and row is not None:
            await worker_stopped(open_session, row, stop)

    async def _ended(self) -> None:
        """Once the worker has exited, or has been killed, wait for the record of its end, which
        goes on when the photo is cut short."""
        self._process = None
        watching, self._watching = self._watching, None
        if watching is not None:
            await asyncio.shield(watching)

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
        process = self._process
        if process is not None and process.returncode is None:
            self._stopped_here.add(process)
            process.kill()
            await process.wait()
        await self._ended()

    async def close(self) -> None:
        """Let the worker exit, at the server's end: its input closes, and it is killed if it
        has not exited within EXIT_SECONDS. The records of the workers' ends are written before
        it returns, while the database is still open."""
        process = self._process
        if process is not None and process.returncode is None:
            assert process.stdin is not None
            process.stdin.close()
            try:
                await asyncio.wait_for(process.wait(), EXIT_SECONDS)
            except TimeoutError:
                self._stopped_here.add(process)
                process.kill()
                await process.wait()
        await self._ended()
        await asyncio.gather(*self._watchers)


def get_background_blur(request: Request) -> BackgroundBlur:
    """The background blur that the lifespan in `app/main.py` built."""
    return request.app.state.background_blur


BackgroundBlurDep = Annotated[BackgroundBlur, Depends(get_background_blur)]
