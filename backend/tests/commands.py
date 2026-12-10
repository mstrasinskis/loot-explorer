"""The commands as a test runs them: on the test's settings and database, with the arguments and
the lines of stdin that the test gives."""

import io
import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from types import ModuleType

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

import app.commands
from app.commands import Command
from app.config import Settings
from app.llm.embeddings import OpenRouterEmbeddings


def run_on(
    monkeypatch: pytest.MonkeyPatch,
    module: ModuleType,
    settings: Settings,
    engine: AsyncEngine,
    argv: list[str],
    stdin: str,
) -> None:
    """Make the command of `module` open the test's settings and engine, which it leaves open,
    with `argv` after its name and `stdin` piped, as a script would run it. A command that opens
    only the settings gets the test's."""

    @asynccontextmanager
    async def open_command() -> AsyncGenerator[Command]:
        async with httpx.AsyncClient() as http_client:
            yield Command(
                settings, engine, http_client, OpenRouterEmbeddings(http_client, settings)
            )

    monkeypatch.setattr(app.commands, "open_command", open_command)
    monkeypatch.setattr(app.commands, "open_settings", lambda: settings)
    for name, opened in (("open_command", open_command), ("open_settings", lambda: settings)):
        if hasattr(module, name):
            monkeypatch.setattr(module, name, opened)
    monkeypatch.setattr(sys, "argv", [module.__name__, *argv])
    monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
