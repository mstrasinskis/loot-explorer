"""Periodic jobs: work that the backend's process does on its own, at startup and then at each
interval, such as the deletion of the photos that no row names any more (ADR-0027).

A job is a name, an interval and a function without arguments, which the lifespan in
`app/main.py` builds over the app's state. `running()` runs each job in a task of its own while
the app runs. A failed run is logged by its type alone, and the job runs again at its next
interval, so a job must be safe to run again, and to run beside a request that does the same.
"""

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PeriodicJob:
    name: str
    interval_seconds: float
    run: Callable[[], Awaitable[None]]


@asynccontextmanager
async def running(jobs: Sequence[PeriodicJob]) -> AsyncIterator[None]:
    """Run every job until the block ends, then cancel the runs that are still going."""
    tasks = [asyncio.create_task(_repeat(job), name=job.name) for job in jobs]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def _repeat(job: PeriodicJob) -> None:
    while True:
        try:
            await job.run()
        except Exception as error:
            # Only the type, because a message can hold an account ID or a path.
            logger.warning(
                "periodic job %s", json.dumps({"job": job.name, "error": type(error).__name__})
            )
        await asyncio.sleep(job.interval_seconds)
