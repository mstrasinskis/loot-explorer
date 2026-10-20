from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import URL

from app import config
from app.config import Settings


def test_env_file_is_resolved_from_the_backend_directory() -> None:
    backend_dir = Path(config.__file__).resolve().parent.parent

    assert Settings.model_config["env_file"] == backend_dir / ".env"


def test_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.openrouter_api_key is None
    assert settings.recognition_model == "google/gemini-3.5-flash-lite"
    assert settings.chat_model == "openai/gpt-5.6-luna"
    assert settings.embedding_model == "voyageai/voyage-4-lite"
    assert settings.openrouter_base_url == "https://openrouter.ai/api/v1"
    assert settings.openrouter_timeout_seconds == 60
    assert settings.max_upload_bytes == 8_388_608
    assert settings.cors_allowed_origins == ["http://localhost:5173"]
    assert settings.mcp_allowed_hosts == ["127.0.0.1:*", "localhost:*"]
    assert (
        settings.database_url == "postgresql+asyncpg://loot_explorer@127.0.0.1:5432/loot_explorer"
    )
    assert settings.postgres_password is None
    assert settings.photo_dir == config.BACKEND_DIR / "data" / "photos"
    assert settings.photo_store == "directory"
    assert settings.supabase_url is None
    assert settings.supabase_secret_key is None
    assert settings.supabase_storage_bucket == "loot"
    assert settings.signup_password is None
    assert settings.langsmith_api_key is None
    assert settings.langsmith_project == "loot-explorer"
    assert settings.langsmith_endpoint == "https://eu.api.smith.langchain.com"


def test_cors_origins_are_comma_separated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", " http://localhost:5173 ,http://127.0.0.1:5173,")

    settings = Settings(_env_file=None)

    assert settings.cors_allowed_origins == ["http://localhost:5173", "http://127.0.0.1:5173"]


def test_mcp_hosts_are_comma_separated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MCP_ALLOWED_HOSTS", "loot-explorer-api.onrender.com, 127.0.0.1:*,")

    settings = Settings(_env_file=None)

    assert settings.mcp_allowed_hosts == ["loot-explorer-api.onrender.com", "127.0.0.1:*"]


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


def test_env_example_gives_the_defaults() -> None:
    settings = Settings(_env_file=config.BACKEND_DIR / ".env.example")

    assert settings == Settings(_env_file=None)


def test_environment_wins_over_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("RECOGNITION_MODEL=openai/gpt-5-mini\n")
    monkeypatch.setenv("RECOGNITION_MODEL", "openai/gpt-5-nano")

    settings = Settings(_env_file=env_file)

    assert settings.recognition_model == "openai/gpt-5-nano"


def test_any_model_id_is_accepted(make_settings: Callable[..., Settings]) -> None:
    # Nothing lists the models the app accepts. A wrong ID fails on the first request to it.
    settings = make_settings(
        recognition_model="acme/vision-1", chat_model="acme/chat-1", embedding_model="acme/embed-1"
    )

    assert (settings.recognition_model, settings.chat_model, settings.embedding_model) == (
        "acme/vision-1",
        "acme/chat-1",
        "acme/embed-1",
    )


def test_api_key_is_kept_secret(make_settings: Callable[..., Settings]) -> None:
    settings = make_settings(openrouter_api_key="dummy-value")

    assert "dummy-value" not in repr(settings)
    assert settings.openrouter_api_key is not None
    assert settings.openrouter_api_key.get_secret_value() == "dummy-value"


def test_database_url_with_a_password_is_rejected_without_echoing_it() -> None:
    url = URL.create(
        "postgresql+asyncpg", username="loot_explorer", password="dummy-value", host="db"
    )

    with pytest.raises(ValidationError, match="Set POSTGRES_PASSWORD instead") as error:
        Settings(_env_file=None, database_url=url.render_as_string(hide_password=False))

    assert "dummy-value" not in str(error.value)


def test_postgres_password_is_kept_secret(make_settings: Callable[..., Settings]) -> None:
    settings = make_settings(postgres_password="dummy-value")

    assert "dummy-value" not in repr(settings)


def test_supabase_secret_key_is_kept_secret(make_settings: Callable[..., Settings]) -> None:
    settings = make_settings(supabase_secret_key="dummy-value")

    assert "dummy-value" not in repr(settings)
    assert settings.supabase_secret_key is not None
    assert settings.supabase_secret_key.get_secret_value() == "dummy-value"


def test_signup_password_is_kept_secret(make_settings: Callable[..., Settings]) -> None:
    settings = make_settings(signup_password="dummy-signup-password")

    assert "dummy-signup-password" not in repr(settings)
    assert settings.signup_password is not None
    assert settings.signup_password.get_secret_value() == "dummy-signup-password"


def test_langsmith_api_key_is_kept_secret(make_settings: Callable[..., Settings]) -> None:
    settings = make_settings(langsmith_api_key="dummy-value")

    assert "dummy-value" not in repr(settings)
    assert settings.langsmith_api_key is not None
    assert settings.langsmith_api_key.get_secret_value() == "dummy-value"


@pytest.mark.parametrize(
    ("password", "problem"),
    [
        ("x" * 15, "must be 16 to 128 characters"),
        ("x" * 129, "must be 16 to 128 characters"),
        ("xxxxxxxxxxxxxxxx ", "must not start or end with whitespace"),
        ("\txxxxxxxxxxxxxxxx", "must not start or end with whitespace"),
        # An environment variable holds bytes that are not UTF-8 as surrogates.
        ("xxxxxxxxxxxxxxxx\udcff", "must be UTF-8 text"),
    ],
)
def test_signup_password_is_checked_without_echoing_it(
    make_settings: Callable[..., Settings], password: str, problem: str
) -> None:
    with pytest.raises(ValidationError, match=problem) as error:
        make_settings(signup_password=password)

    assert "xxxxxxxxxxxxxxx" not in str(error.value)


def test_signup_password_of_the_bounds_is_accepted(make_settings: Callable[..., Settings]) -> None:
    for password in ("x" * 16, "x" * 128, "a sign-up pass phrase"):
        settings = make_settings(signup_password=password)

        assert settings.signup_password is not None
        assert settings.signup_password.get_secret_value() == password


def test_supabase_url_loses_its_trailing_slash(make_settings: Callable[..., Settings]) -> None:
    settings = make_settings(supabase_url="https://example.supabase.co/")

    assert settings.supabase_url == "https://example.supabase.co"


def test_unknown_photo_store_is_rejected(make_settings: Callable[..., Settings]) -> None:
    with pytest.raises(ValidationError, match="'directory' or 'supabase'"):
        make_settings(photo_store="s3")


def test_relative_photo_dir_is_resolved_from_the_backend_directory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PHOTO_DIR", "elsewhere/photos")

    settings = Settings(_env_file=None)

    assert settings.photo_dir == config.BACKEND_DIR / "elsewhere" / "photos"
