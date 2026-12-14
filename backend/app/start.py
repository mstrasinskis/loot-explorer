"""The image's start, `python -m app.start` (docs/adr/0033-one-image-with-sqlite.md): it checks
the settings, names those in effect in the log, applies the migrations, makes the knowledge base
match the library in the image, embeds the items that a failure or a new embedding left without a
current vector, and then serves the app, the API and the built frontend, with one worker on PORT.

A failed migration stops the start. A failed ingestion or backfill does not: the server starts,
the log says what is behind, and the next start tries again. In development the server runs with
uvicorn's `--reload` instead, and the migrations, the ingestion and the backfill are commands of
their own.

A SIGTERM before the server starts, such as `docker stop`, ends the start with the status 143 and
no server: at once while it loads its modules, which takes about a second in the image, and once
the step's process has ended while it migrates, ingests or embeds. While the server serves,
uvicorn handles it. Two moments are left without a handler, in which the signal is lost: the
interpreter's own start, before the first lines of this module, and the moment between the start
giving the signal back and uvicorn taking it.
"""

import os
import signal
import sys
from types import FrameType

# The exit status of a start that a SIGTERM stopped, as that of a process that the signal ends
STOPPED = 128 + signal.SIGTERM
STOPPED_MESSAGE = "The server did not start: the start was stopped."


def stop_while_loading(signum: int, frame: FrameType | None) -> None:
    """End a start that a SIGTERM stops while it loads its modules, before its log is set up,
    with a line in the shape of the log's."""
    os.write(sys.stderr.fileno(), f"INFO:     app.start {STOPPED_MESSAGE}\n".encode())
    sys.exit(STOPPED)


if __name__ == "__main__":
    # In the image the start is the container's first process, for which the kernel drops a
    # signal that has no handler, and the imports below take about a second there. The tests
    # import this module, and it sets no handler then.
    signal.signal(signal.SIGTERM, stop_while_loading)

import json
import logging
import subprocess

import uvicorn
from pydantic import SecretStr, ValidationError, ValidationInfo, field_validator

from app.commands import run_as_image_user
from app.config import BACKEND_DIR, Settings
from app.main import configure_logging

# Every interface of the container. The host's port mapping decides who reaches it.
HOST = "0.0.0.0"
MIGRATE = [
    sys.executable,
    "-m",
    "alembic",
    "-c",
    str(BACKEND_DIR / "alembic.ini"),
    "upgrade",
    "head",
]
INGEST = [sys.executable, "-m", "app.knowledge.ingest"]
# Embeds what no current vector covers, which is nothing on most starts, and so spends nothing
BACKFILL = [sys.executable, "-m", "app.search.backfill"]

# The keys that the server needs and Settings leaves optional, with what a start says of each
# missing one after its name
REQUIRED_KEYS = {
    "openrouter_api_key": (
        "is not set. Every model of the app runs on OpenRouter, at the cost of whoever runs the "
        "instance: make a key on openrouter.ai and set it."
    ),
}

# Under "app", whose handler configure_logging() sets, as `python -m` names this module __main__
logger = logging.getLogger("app.start")


class StartSettings(Settings):
    """The settings of a start, with the OpenRouter key required, so that a missing key is a
    problem of the same validation as a wrong value, and one start names them all."""

    @field_validator(*REQUIRED_KEYS)
    @classmethod
    def require_key(cls, value: SecretStr | None, info: ValidationInfo) -> SecretStr:
        if value is None:
            raise ValueError(REQUIRED_KEYS[info.field_name or ""])
        return value


def load_settings() -> Settings:
    """The settings from the environment and backend/.env, as the app reads them."""
    return StartSettings()


def read_settings() -> Settings | None:
    """The settings, or None, with every problem in the log by its setting's name, whether a
    wrong value or a missing key. Neither the log nor the error holds a value, which could be a
    secret."""
    try:
        return load_settings()
    except ValidationError as error:
        for problem in error.errors():
            name = ".".join(str(part) for part in problem["loc"]).upper()
            logger.error("%s %s", name, problem["msg"].removeprefix("Value error, "))
        return None


def settings_in_effect(settings: Settings) -> dict[str, object]:
    """What the log says of the settings at a start: no secret, only whether one is set."""
    return {
        "data_dir": str(settings.data_dir),
        "base_url": settings.base_url,
        "static_dir": None if settings.static_dir is None else str(settings.static_dir),
        "port": settings.port,
        "source_url": settings.source_url,
        "recognition_model": settings.recognition_model,
        "chat_model": settings.chat_model,
        "thorough_chat_model": settings.thorough_chat_model,
        "embedding_model": settings.embedding_model,
        "transcription_model": settings.transcription_model,
        "background_blur_model": settings.background_blur_model,
        "log_level": settings.log_level,
        "log_format": settings.log_format,
        "signup_password": settings.signup_password is not None,
        "tracing": settings.langsmith_api_key is not None,
    }


class Stopped(Exception):
    """A SIGTERM before the server starts, such as `docker stop` sends."""


def stop(signum: int, frame: FrameType | None) -> None:
    raise Stopped


def run_step(command: list[str]) -> bool:
    """Run a step of the start in a process of its own, whose output goes to the log as it is,
    and say whether it succeeded. A stop ends the step's process before it ends the start."""
    with subprocess.Popen(command, cwd=BACKEND_DIR) as process:
        try:
            return process.wait() == 0
        except Stopped:
            process.terminate()
            process.wait()
            raise


def prepare() -> Settings | None:
    """What comes before the server, in order, or None when the server must not start."""
    settings = read_settings()
    if settings is None:
        logger.error("The server did not start: a setting is missing or wrong.")
        return None
    run_as_image_user(settings.data_dir)
    configure_logging(settings.log_level, settings.log_format)
    logger.info("settings %s", json.dumps(settings_in_effect(settings)))
    if not run_step(MIGRATE):
        logger.error("The server did not start: the migrations failed.")
        return None
    if not run_step(INGEST):
        logger.warning(
            "The knowledge base is behind the library in the image, because the ingestion "
            "failed. The server starts all the same, and the next start tries again."
        )
    if not run_step(BACKFILL):
        logger.warning(
            "Some things may have no current embedding, which the searches need to find them, "
            "because the backfill failed. The server starts all the same, and the next start "
            "tries again."
        )
    return settings


def main() -> int:
    configure_logging()
    # From here on, a stop ends the step that runs before it ends the start.
    previous = signal.signal(signal.SIGTERM, stop)
    if previous is stop_while_loading:
        # The start's own, set before its imports: the process's default comes back instead.
        previous = signal.SIG_DFL
    try:
        settings = prepare()
    except Stopped:
        logger.info(STOPPED_MESSAGE)
        return STOPPED
    finally:
        # While the server serves, uvicorn handles SIGTERM itself, and at its end it gives the
        # signal again to the handler it found, which must not be one of the start's.
        signal.signal(signal.SIGTERM, previous)
    if settings is None:
        return 1
    # RequestLog writes each request's line, so uvicorn's own would only repeat it.
    uvicorn.run(
        "app.main:create_app",
        factory=True,
        host=HOST,
        port=settings.port,
        access_log=False,
        log_level=settings.log_level,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
