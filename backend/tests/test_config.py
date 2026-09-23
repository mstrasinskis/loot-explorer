from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import ValidationError

from app import config
from app.config import Settings


def test_env_file_is_resolved_from_the_backend_directory() -> None:
    backend_dir = Path(config.__file__).resolve().parent.parent

    assert Settings.model_config["env_file"] == backend_dir / ".env"


def test_defaults(make_settings: Callable[..., Settings]) -> None:
    settings = make_settings(openrouter_api_key=None)

    assert settings.openrouter_api_key is None
    assert settings.recognition_model == "google/gemini-3.5-flash-lite"
    assert settings.openrouter_base_url == "https://openrouter.ai/api/v1"
    assert settings.openrouter_timeout_seconds == 60
    assert settings.max_upload_bytes == 8_388_608
    assert settings.cors_allowed_origins == ["http://localhost:5173"]


def test_cors_origins_are_comma_separated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", " http://localhost:5173 ,http://127.0.0.1:5173,")

    settings = Settings(_env_file=None)

    assert settings.cors_allowed_origins == ["http://localhost:5173", "http://127.0.0.1:5173"]


def test_env_file_values_are_read_and_empty_values_fall_back(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "OPENROUTER_API_KEY=\n"
        "RECOGNITION_MODEL=openai/gpt-5-mini\n"
        "OPENROUTER_TIMEOUT_SECONDS=\n"
        "UNRELATED_VARIABLE=ignored\n"
    )

    settings = Settings(_env_file=env_file)

    assert settings.openrouter_api_key is None
    assert settings.recognition_model == "openai/gpt-5-mini"
    assert settings.openrouter_timeout_seconds == 60


def test_env_example_gives_the_defaults(make_settings: Callable[..., Settings]) -> None:
    settings = Settings(_env_file=config.BACKEND_DIR / ".env.example")

    assert settings == make_settings(openrouter_api_key=None)


def test_environment_wins_over_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("RECOGNITION_MODEL=openai/gpt-5-mini\n")
    monkeypatch.setenv("RECOGNITION_MODEL", "openai/gpt-5-nano")

    settings = Settings(_env_file=env_file)

    assert settings.recognition_model == "openai/gpt-5-nano"


def test_unknown_recognition_model_is_rejected(make_settings: Callable[..., Settings]) -> None:
    with pytest.raises(ValidationError, match="must be a model listed"):
        make_settings(recognition_model="openai/not-a-model")


def test_api_key_is_kept_secret(make_settings: Callable[..., Settings]) -> None:
    settings = make_settings(openrouter_api_key="dummy-value")

    assert "dummy-value" not in repr(settings)
    assert settings.openrouter_api_key is not None
    assert settings.openrouter_api_key.get_secret_value() == "dummy-value"
