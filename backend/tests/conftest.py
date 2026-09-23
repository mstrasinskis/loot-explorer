from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

# A dummy. Tests never call the real provider.
TEST_API_KEY = "test-openrouter-key"


@pytest.fixture(autouse=True)
def isolate_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep variables exported in the developer's shell out of the tests."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)


@pytest.fixture
def make_settings() -> Callable[..., Settings]:
    """Build settings for a test. They never read `backend/.env`."""

    def build(**overrides: object) -> Settings:
        values: dict[str, object] = {"openrouter_api_key": TEST_API_KEY, **overrides}
        return Settings(_env_file=None, **values)

    return build


@pytest.fixture
def client(make_settings: Callable[..., Settings]) -> Iterator[TestClient]:
    with TestClient(create_app(make_settings())) as test_client:
        yield test_client
