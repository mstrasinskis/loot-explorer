"""Whether the client of a request has left, for a route that answers only once its work has
ended, and so learns of a client that left from nothing that it sends."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import Request

# The status of a request whose client left before its answer, which no client reads, as nginx
# logs one
CLIENT_LEFT_STATUS = 499


class ClientLeft(Exception):
    """The client left, and the route stopped its work. `create_app()` answers it with 499."""


@asynccontextmanager
async def watching_the_client(request: Request) -> AsyncGenerator[asyncio.Event]:
    """An event that is set once the client leaves, for a route whose body has been read. The
    server tells of it on the request's next receive, which waits until the client leaves or
    the response has ended, so a task of its own waits there."""
    left = asyncio.Event()

    async def watch() -> None:
        while (await request.receive())["type"] != "http.disconnect":
            pass
        left.set()

    watcher = asyncio.create_task(watch())
    try:
        yield left
    finally:
        watcher.cancel()
