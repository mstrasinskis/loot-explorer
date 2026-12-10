"""A stand-in for the LangSmith client, which records what the tracer sends. The real client
sends from a thread of its own, with `requests`, which respx cannot mock, so no test builds
one."""

import uuid
from typing import Any, cast

from langsmith import Client

from app.llm.tracing import Tracing


class RecordingClient:
    """What `LangChainTracer` asks of `langsmith.Client`: a run's creation when it starts, its
    update when it ends, and a flush. The agent's middlewares are traced by LangSmith's own run
    helpers, which look for an OpenTelemetry exporter on the client."""

    otel_exporter = None

    def __init__(self) -> None:
        self.created: list[dict[str, Any]] = []
        self.updated: list[dict[str, Any]] = []
        self.flushed: list[float | None] = []

    def create_run(self, **run: Any) -> None:
        self.created.append(run)

    def update_run(self, **run: Any) -> None:
        self.updated.append(run)

    def flush(self, timeout: float | None = None) -> None:
        self.flushed.append(timeout)

    def tree(self, root_id: uuid.UUID) -> list[dict[str, Any]]:
        """The created runs of the trace whose root is `root_id`, in the order of their starts."""
        return [run for run in self.created if run["trace_id"] == root_id]

    def roots(self) -> list[dict[str, Any]]:
        """The created runs that have no parent."""
        return [run for run in self.created if run.get("parent_run_id") is None]


def tracing_through(client: RecordingClient) -> Tracing:
    """The tracing of the project `loot-explorer` through `client`."""
    # The recording client has what the tracer asks of LangSmith's, but not its type.
    return Tracing(cast(Client, client), "loot-explorer")
