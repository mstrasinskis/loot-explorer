"""What the commands share. `uv run python -m app.seed`, `app.search.backfill` and
`app.knowledge.ingest` open the same resources, count their embedding requests the same way and
report a failure in the same words, and the commands that take a name or a password read them
the same way."""

import getpass
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.auth.passwords import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH
from app.config import Settings
from app.db import create_engine
from app.errors import ApiError
from app.llm.embeddings import OpenRouterEmbeddings
from app.schemas import Usage


@dataclass
class Command:
    """What a command opens: the settings, the engine, an HTTP client and the embeddings client
    on it."""

    settings: Settings
    engine: AsyncEngine
    http_client: httpx.AsyncClient
    embeddings: OpenRouterEmbeddings

    def session(self) -> AsyncSession:
        # As the app's sessions, because the service functions read objects after a commit.
        return AsyncSession(self.engine, expire_on_commit=False)

    def sessionmaker(self) -> async_sessionmaker[AsyncSession]:
        return async_sessionmaker(self.engine, expire_on_commit=False)


@asynccontextmanager
async def open_command() -> AsyncIterator[Command]:
    """Open a command's resources from the environment and `backend/.env`, and dispose of the
    engine at the end."""
    settings = Settings()
    engine = create_engine(settings)
    try:
        async with httpx.AsyncClient() as http_client:
            yield Command(
                settings, engine, http_client, OpenRouterEmbeddings(http_client, settings)
            )
    finally:
        await engine.dispose()


@dataclass
class RequestCounts:
    """The embedding requests of a command, with their tokens and cost, for its summary."""

    requests: int = 0
    tokens: int = 0
    cost_cents: float = 0.0

    def add_usage(self, usage: Usage) -> None:
        self.tokens += usage.total_tokens
        self.cost_cents += usage.cost_cents

    def summary_lines(self) -> list[str]:
        return [
            f"Requests: {self.requests}",
            f"Tokens: {self.tokens}",
            f"Cost: {self.cost_cents:.6f} cents",
        ]


def report_failure(error: ApiError | SQLAlchemyError, command: str) -> int:
    """Say on stderr why the command stopped, and return its exit status. A database error gives
    only its type, because its message can hold an account ID."""
    if isinstance(error, ApiError):
        print(f"Embedding failed, so the {command} stopped: {error.message}", file=sys.stderr)
    else:
        print(
            f"The database failed, so the {command} stopped: {type(error).__name__}",
            file=sys.stderr,
        )
    return 1


def read_line(prompt: str) -> str:
    """A line from stdin: typed at a terminal after the prompt, or piped."""
    if sys.stdin.isatty():
        return input(prompt).strip()
    return sys.stdin.readline().strip()


def read_secret(prompt: str) -> str:
    """A secret line from stdin: typed without an echo at a terminal, or piped. It keeps its
    spaces, since a password may have them at its ends."""
    if sys.stdin.isatty():
        return getpass.getpass(prompt)
    return sys.stdin.readline().removesuffix("\n")


def read_new_password() -> str | None:
    """A new password from stdin, typed twice without an echo at a terminal, or piped once, or
    None, with the reason on stderr, when it is too short, too long or typed differently."""
    password = read_secret("New password: ")
    if sys.stdin.isatty() and read_secret("The same password again: ") != password:
        print("The two passwords differ.", file=sys.stderr)
        return None
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        print(
            f"A password has {MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters.",
            file=sys.stderr,
        )
        return None
    return password
