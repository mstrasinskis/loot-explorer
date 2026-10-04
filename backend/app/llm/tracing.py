"""LangSmith tracing of the assistant's runs (docs/adr/0015-langsmith-tracing.md).

With `LANGSMITH_API_KEY` set, one client sends the runs to LangSmith from a thread of its own,
and each run gets a tracer for the agent's callbacks. Without the key, nothing is built, and
nothing leaves the machine.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from langchain_core.tracers.langchain import LangChainTracer
from langsmith import Client

from app.config import Settings

# How long a shutdown waits for the traces still queued
FLUSH_TIMEOUT_SECONDS = 5


@dataclass
class Tracing:
    """The client, and the project that the runs go to."""

    client: Client
    project: str

    def tracer(self, metadata: Mapping[str, str] | None = None) -> LangChainTracer:
        """The callback handler of one run. It sends the run's tree, each model and tool call
        included, to the project, with `metadata` on every run of the tree."""
        return LangChainTracer(project_name=self.project, client=self.client, metadata=metadata)

    def flush(self) -> None:
        """Send what is still queued, for `FLUSH_TIMEOUT_SECONDS` at most."""
        self.client.flush(timeout=FLUSH_TIMEOUT_SECONDS)


def build_tracing(settings: Settings, *, project: str | None = None) -> Tracing | None:
    """The tracing that the settings ask for: None without `LANGSMITH_API_KEY`. The runs go to
    `project`, or to the settings' project."""
    if settings.langsmith_api_key is None:
        return None
    client = Client(
        api_url=settings.langsmith_endpoint,
        api_key=settings.langsmith_api_key.get_secret_value(),
    )
    return Tracing(client, project or settings.langsmith_project)


def get_tracing(request: Request) -> Tracing | None:
    """The tracing that the lifespan in `app/main.py` built, None without a key."""
    return request.app.state.tracing


TracingDep = Annotated[Tracing | None, Depends(get_tracing)]
