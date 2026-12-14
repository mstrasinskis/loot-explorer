"""The record of the background blur's workers that stopped unexpectedly, in
`background_blur_workers` (docs/adr/0044-background-blur-by-a-model-in-the-image.md), so that an
instance with too little memory for its BACKGROUND_BLUR_MODEL says so in its log and its health
check, after a restart too.

A worker's row is written as it starts and deleted when it ends as it should: idle, at the
server's end, or stopped by the server itself after a photo that took too long or was cut short.
What stays is a stop:
- a worker that the system stopped, or that failed, with its exit status: -9 when Linux stopped it
  for want of memory, which it does to the worker before the server (app/background_blur/worker.py);
- a worker that still ran when the whole server stopped, which the next start finds: a host stops
  an instance that goes beyond its memory that way.

A write that fails costs the record and never the photo: it logs its error's type and goes on.
"""

import json
import logging
import signal
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import SQLAlchemyError

from app.db import SessionFactory
from app.models import BackgroundBlurWorker

logger = logging.getLogger(__name__)

# What to change, in the log line of a stop that the memory may explain
ADVICE = "give the instance more memory, or set BACKGROUND_BLUR_MODEL to a smaller input or to off."


@dataclass(frozen=True)
class Stop:
    """A worker that stopped unexpectedly."""

    # When the server learned of it: at once, or at its next start when it stopped too
    stopped_at: datetime
    # The BACKGROUND_BLUR_MODEL that the worker ran
    model: str
    # Negative for the signal that stopped it; None when the whole server stopped
    exit_status: int | None


def log_stop(stop: Stop) -> None:
    """Say a stop in the server's log, with what to change when the memory may explain it."""
    fields = json.dumps({"model": stop.model, "exit_status": stop.exit_status})
    if stop.exit_status is None:
        logger.error(
            "The server stopped while the background blur's worker ran, as a host stops an "
            "instance that goes beyond its memory. If the memory was why, %s %s",
            ADVICE,
            fields,
        )
    elif stop.exit_status == -signal.SIGKILL:
        logger.error(
            "The background blur's worker was stopped by SIGKILL, which Linux sends when the "
            "memory runs out: %s %s",
            ADVICE,
            fields,
        )
    else:
        logger.error("The background blur's worker stopped unexpectedly. %s", fields)


def _not_recorded(error: SQLAlchemyError) -> None:
    logger.warning(
        "background blur stops not recorded %s", json.dumps({"error": type(error).__name__})
    )


async def worker_started(open_session: SessionFactory, model: str) -> int | None:
    """The row of a worker that has just started, or None when it could not be written."""
    try:
        async with open_session() as session:
            worker = BackgroundBlurWorker(model=model, started_at=datetime.now(UTC))
            session.add(worker)
            await session.commit()
            return worker.id
    except SQLAlchemyError as error:
        _not_recorded(error)
        return None


async def worker_ended(open_session: SessionFactory, row: int) -> None:
    """Forget a worker that ended as it should."""
    try:
        async with open_session() as session:
            await session.execute(
                delete(BackgroundBlurWorker).where(BackgroundBlurWorker.id == row)
            )
            await session.commit()
    except SQLAlchemyError as error:
        _not_recorded(error)


async def worker_stopped(open_session: SessionFactory, row: int, stop: Stop) -> None:
    """Keep the row of a worker that stopped unexpectedly, as a stop."""
    try:
        async with open_session() as session:
            await session.execute(
                update(BackgroundBlurWorker)
                .where(BackgroundBlurWorker.id == row)
                .values(stopped_at=stop.stopped_at, exit_status=stop.exit_status)
            )
            await session.commit()
    except SQLAlchemyError as error:
        _not_recorded(error)


async def stopped_with_the_server(open_session: SessionFactory) -> list[Stop]:
    """At the server's start, before any worker: the workers that still ran when it last
    stopped, each kept as a stop of now."""
    now = datetime.now(UTC)
    try:
        async with open_session() as session:
            models = await session.scalars(
                update(BackgroundBlurWorker)
                .where(BackgroundBlurWorker.stopped_at.is_(None))
                .values(stopped_at=now)
                .returning(BackgroundBlurWorker.model)
            )
            stopped = [Stop(now, model, None) for model in models]
            await session.commit()
    except SQLAlchemyError as error:
        _not_recorded(error)
        return []
    return stopped


async def recorded_stops(open_session: SessionFactory) -> tuple[int, Stop | None]:
    """How many workers stopped unexpectedly, and the last."""
    stopped = BackgroundBlurWorker.stopped_at.is_not(None)
    try:
        async with open_session() as session:
            count = await session.scalar(
                select(func.count()).select_from(BackgroundBlurWorker).where(stopped)
            )
            last = await session.scalar(
                select(BackgroundBlurWorker)
                .where(stopped)
                .order_by(BackgroundBlurWorker.stopped_at.desc(), BackgroundBlurWorker.id.desc())
                .limit(1)
            )
    except SQLAlchemyError as error:
        _not_recorded(error)
        return 0, None
    if last is None or last.stopped_at is None:
        return count or 0, None
    return count or 0, Stop(last.stopped_at, last.model, last.exit_status)
