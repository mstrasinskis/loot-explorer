"""The image's start, `python -m app.start` (docs/adr/0033-one-image-with-sqlite.md): it checks
the settings, names those in effect in the log, applies the migrations, makes the knowledge base
match the library in the image, and then serves the app, the API and the built frontend, with one
worker on PORT.

A failed migration stops the start. A failed ingestion does not: the server starts, the log says
that the knowledge base is behind, and the next start tries again. A SIGTERM before the server
starts, such as `docker stop`, ends the step that runs and the start; while the server serves,
uvicorn handles it. In development the server runs with uvicorn's `--reload` instead, and the
migrations and the ingestion are commands of their own.
"""

import json
import logging
import signal
import subprocess
import sys
from types import FrameType

import uvicorn
from pydantic import ValidationError

from app.auth.keys import InstanceKeyError, instance_wrapping_key
from app.commands import run_as_image_user
from app.config import BACKEND_DIR, Settings, get_settings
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
# The exit status of a start that a SIGTERM stopped, as that of a process that the signal ends
STOPPED = 128 + signal.SIGTERM

# Under "app", whose handler configure_logging() sets, as `python -m` names this module __main__
logger = logging.getLogger("app.start")


def read_settings() -> Settings | None:
    """The settings, or None, with each problem in the log by its setting's name. Neither the
    log nor the error holds a value, which could be a secret."""
    try:
        settings = get_settings()
    except ValidationError as error:
        for problem in error.errors():
            name = ".".join(str(part) for part in problem["loc"]).upper()
            logger.error("%s %s", name, problem["msg"].removeprefix("Value error, "))
        return None
    if settings.openrouter_api_key is None:
        logger.error(
            "OPENROUTER_API_KEY is not set. Every model of the app runs on OpenRouter, at the "
            "cost of whoever runs the instance: make a key on openrouter.ai and set it."
        )
        return None
    try:
        instance_wrapping_key(settings)
    except InstanceKeyError as error:
        logger.error("%s", error)
        return None
    return settings


def settings_in_effect(settings: Settings) -> dict[str, object]:
    """What the log says of the settings at a start: no secret, only whether one is set."""
    return {
        "data_dir": str(settings.data_dir),
        "base_url": settings.base_url,
        "static_dir": None if settings.static_dir is None else str(settings.static_dir),
        "port": settings.port,
        "recognition_model": settings.recognition_model,
        "chat_model": settings.chat_model,
        "embedding_model": settings.embedding_model,
        "transcription_model": settings.transcription_model,
        "privacy_model": settings.privacy_model,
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
    logger.info("settings %s", json.dumps(settings_in_effect(settings)))
    if not run_step(MIGRATE):
        logger.error("The server did not start: the migrations failed.")
        return None
    if not run_step(INGEST):
        logger.warning(
            "The knowledge base is behind the library in the image, because the ingestion "
            "failed. The server starts all the same, and the next start tries again."
        )
    return settings


def main() -> int:
    configure_logging()
    # In the image the start is the container's first process, for which the kernel drops a
    # signal that has no handler: without one, a stop would go unheard until uvicorn sets its
    # own, and Docker would kill the container at the end of its wait.
    previous = signal.signal(signal.SIGTERM, stop)
    try:
        settings = prepare()
    except Stopped:
        logger.info("The server did not start: the start was stopped.")
        return STOPPED
    finally:
        # While the server serves, uvicorn handles SIGTERM itself.
        signal.signal(signal.SIGTERM, previous)
    if settings is None:
        return 1
    uvicorn.run("app.main:create_app", factory=True, host=HOST, port=settings.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
