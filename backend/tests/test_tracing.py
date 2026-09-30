"""The LangSmith tracing of ADR-0015: what the settings build, a run's tracer, the flush, and
the app's lifespan. No test builds the real client, which would send from a thread of its own,
so a fake stands in for it."""

from collections.abc import Callable
from typing import Any

import pytest
from langchain_core.tracers.langchain import LangChainTracer

from app.config import Settings
from app.llm import tracing as tracing_module
from app.llm.tracing import FLUSH_TIMEOUT_SECONDS, Tracing, build_tracing
from app.main import create_app
from tests.tracing import RecordingClient

pytestmark = pytest.mark.anyio

ENDPOINT = "https://eu.api.smith.langchain.com"


class FakeClient(RecordingClient):
    """Stands in for `langsmith.Client`, and keeps what it was built with."""

    def __init__(self, **options: Any) -> None:
        super().__init__()
        self.options = options


@pytest.fixture(autouse=True)
def fake_client(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tracing_module, "Client", FakeClient)


def test_nothing_is_built_without_a_key(make_settings: Callable[..., Settings]) -> None:
    assert build_tracing(make_settings()) is None


def test_the_key_builds_a_client_for_the_endpoint_and_the_project(
    make_settings: Callable[..., Settings],
) -> None:
    tracing = build_tracing(make_settings(langsmith_api_key="dummy-value"))

    assert tracing is not None
    assert isinstance(tracing.client, FakeClient)
    assert tracing.client.options == {"api_url": ENDPOINT, "api_key": "dummy-value"}
    assert tracing.project == "loot-explorer"


def test_the_settings_choose_the_endpoint_and_the_project(
    make_settings: Callable[..., Settings],
) -> None:
    tracing = build_tracing(
        make_settings(
            langsmith_api_key="dummy-value",
            langsmith_project="mine",
            langsmith_endpoint="https://api.smith.langchain.com",
        )
    )

    assert tracing is not None
    assert isinstance(tracing.client, FakeClient)
    assert tracing.client.options["api_url"] == "https://api.smith.langchain.com"
    assert tracing.project == "mine"


def test_the_caller_can_choose_the_project(make_settings: Callable[..., Settings]) -> None:
    tracing = build_tracing(make_settings(langsmith_api_key="dummy-value"), project="checks")

    assert tracing is not None
    assert tracing.project == "checks"


def test_a_tracer_sends_to_the_project_through_the_client() -> None:
    client = RecordingClient()

    tracer = Tracing(client, "loot-explorer").tracer({"case": "blue"})

    assert isinstance(tracer, LangChainTracer)
    assert tracer.project_name == "loot-explorer"
    assert tracer.client is client
    assert tracer.tracing_metadata == {"case": "blue"}


def test_a_flush_waits_a_bounded_time() -> None:
    client = RecordingClient()

    Tracing(client, "loot-explorer").flush()

    assert client.flushed == [FLUSH_TIMEOUT_SECONDS]


async def test_the_app_builds_no_tracing_without_a_key(
    make_settings: Callable[..., Settings],
) -> None:
    app = create_app(make_settings())

    async with app.router.lifespan_context(app):
        assert app.state.tracing is None


async def test_the_app_builds_the_tracing_at_startup_and_flushes_it_at_shutdown(
    make_settings: Callable[..., Settings],
) -> None:
    app = create_app(make_settings(langsmith_api_key="dummy-value"))

    async with app.router.lifespan_context(app):
        tracing = app.state.tracing
        assert isinstance(tracing, Tracing)
        assert isinstance(tracing.client, FakeClient)
        assert tracing.client.flushed == []

    assert tracing.client.flushed == [FLUSH_TIMEOUT_SECONDS]
