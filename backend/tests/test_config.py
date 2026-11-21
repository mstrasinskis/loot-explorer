import re
import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import ValidationError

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
    assert settings.base_url == "http://localhost:8000"
    assert settings.passkey_rp_id == "localhost"
    assert settings.static_dir is None
    assert settings.port == 8000
    assert settings.source_url == f"{config.REPOSITORY_URL}/tree/v{config.app_version()}"
    assert settings.data_dir == config.BACKEND_DIR / "data"
    assert settings.database_file == config.BACKEND_DIR / "data" / "loot-explorer.db"
    assert settings.photo_dir == config.BACKEND_DIR / "data" / "photos"
    assert settings.signup_password is None
    assert settings.encryption_key is None
    assert settings.encryption_key_previous is None
    assert settings.langsmith_api_key is None
    assert settings.langsmith_project == "loot-explorer"
    assert settings.langsmith_endpoint == "https://eu.api.smith.langchain.com"


@pytest.mark.parametrize(
    ("value", "origin", "rp_id"),
    [
        ("http://localhost:8000", "http://localhost:8000", "localhost"),
        ("http://localhost:5173/", "http://localhost:5173", "localhost"),
        (" HTTPS://Loot.Example.com:443/ ", "https://loot.example.com", "loot.example.com"),
        ("http://loot.example.com:80", "http://loot.example.com", "loot.example.com"),
        ("https://my-mac.local:5173", "https://my-mac.local:5173", "my-mac.local"),
        ("http://192.168.1.20:8000", "http://192.168.1.20:8000", "192.168.1.20"),
        ("http://[::1]:8000", "http://[::1]:8000", "::1"),
        ("http://[0:0:0:0:0:0:0:1]", "http://[::1]", "::1"),
        # A browser writes an international name in its IDNA form, and compares the relying
        # party in it too.
        ("http://пример.рф", "http://xn--e1afmkfd.xn--p1ai", "xn--e1afmkfd.xn--p1ai"),
        ("https://ПРИМЕР.рф:8443", "https://xn--e1afmkfd.xn--p1ai:8443", "xn--e1afmkfd.xn--p1ai"),
        ("https://xn--e1afmkfd.xn--p1ai", "https://xn--e1afmkfd.xn--p1ai", "xn--e1afmkfd.xn--p1ai"),
        # Without transitional processing, as browsers map it: ß stays, rather than becoming ss.
        ("https://straße.example", "https://xn--strae-oqa.example", "xn--strae-oqa.example"),
    ],
)
def test_base_url_is_kept_as_its_origin_and_its_host_is_the_relying_party(
    monkeypatch: pytest.MonkeyPatch, value: str, origin: str, rp_id: str
) -> None:
    monkeypatch.setenv("BASE_URL", value)

    settings = Settings(_env_file=None)

    assert settings.base_url == origin
    assert settings.passkey_rp_id == rp_id


@pytest.mark.parametrize(
    "value",
    [
        "localhost:8000",
        "ftp://loot.example.com",
        "https://",
        "https://loot.example.com/loot",
        "https://loot.example.com/?a=1",
        "https://loot.example.com/#top",
        "https://person@loot.example.com",
        "https://loot.example.com:99999",
    ],
)
def test_base_url_of_another_shape_is_refused(
    make_settings: Callable[..., Settings], value: str
) -> None:
    with pytest.raises(ValidationError, match="must be the address that people open"):
        make_settings(base_url=value)


@pytest.mark.parametrize(
    "value",
    [
        "http://exa mple.com",
        "http://exa%20mple.com",
        "http://loot_box.example.com",
        "http://-loot.example.com",
        "http://loot-.example.com",
        "http://loot.example.com.",
        "http://loot..example.com",
        f"http://{'a' * 64}.example.com",
        "http://xn--zz.example.com",
        "http://1.2.3.256",
        "http://192.168.1",
        "http://010.0.0.1",
        "http://loot.0x7f",
        "http://[fe80::1%25en0]",
        "http://[::ffff:192.168.1.20]",
    ],
)
def test_base_url_whose_host_is_no_name_and_no_address_is_refused(
    make_settings: Callable[..., Settings], value: str
) -> None:
    with pytest.raises(ValidationError, match="must be the address that people open"):
        make_settings(base_url=value)


def test_the_version_is_the_one_of_the_backends_project() -> None:
    with (config.BACKEND_DIR / "pyproject.toml").open("rb") as file:
        project = tomllib.load(file)["project"]

    assert config.app_version() == project["version"]
    assert re.fullmatch(r"\d+\.\d+\.\d+", config.app_version())


@pytest.mark.parametrize(
    ("value", "kept"),
    [
        ("https://example.com/loot-explorer", "https://example.com/loot-explorer"),
        (
            " https://git.example.org/me/loot/src/tag/v0.2.0 ",
            "https://git.example.org/me/loot/src/tag/v0.2.0",
        ),
        ("http://192.168.1.20:3000/me/loot", "http://192.168.1.20:3000/me/loot"),
    ],
)
def test_source_url_takes_an_http_or_https_address(
    make_settings: Callable[..., Settings], value: str, kept: str
) -> None:
    assert make_settings(source_url=value).source_url == kept


@pytest.mark.parametrize(
    "value",
    [
        "javascript:alert(1)",
        "ftp://example.com/loot",
        "example.com/loot",
        "https://",
        "https://person@example.com/loot",
        "https://example.com:99999/loot",
        "https://example.com/loot explorer",
    ],
)
def test_source_url_of_another_shape_is_refused(
    make_settings: Callable[..., Settings], value: str
) -> None:
    with pytest.raises(ValidationError, match="must be the address of the app's source"):
        make_settings(source_url=value)


def test_relative_static_dir_is_resolved_from_the_backend_directory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STATIC_DIR", "../frontend/dist")

    settings = Settings(_env_file=None)

    assert settings.static_dir == config.BACKEND_DIR / ".." / "frontend" / "dist"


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


@pytest.mark.parametrize("name", ["encryption_key", "encryption_key_previous"])
@pytest.mark.parametrize(
    "value",
    [
        "0f" * 31,
        "0f" * 33,
        "0g" + "0f" * 31,
        " " + "0f" * 32,
        "0f" * 16 + "-" + "0f" * 16,
    ],
)
def test_an_instance_key_of_another_shape_is_refused_without_echoing_it(
    make_settings: Callable[..., Settings], name: str, value: str
) -> None:
    with pytest.raises(ValidationError, match="openssl rand -hex 32") as error:
        make_settings(**{name: value})

    assert "0f0f0f0f" not in str(error.value)


def test_an_instance_key_is_kept_secret(make_settings: Callable[..., Settings]) -> None:
    key = "A1" * 32
    settings = make_settings(encryption_key=key, encryption_key_previous="b2" * 32)

    assert key not in repr(settings)
    assert settings.encryption_key is not None
    assert settings.encryption_key.get_secret_value() == key


def test_relative_data_dir_is_resolved_from_the_backend_directory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATA_DIR", "elsewhere/data")

    settings = Settings(_env_file=None)

    assert settings.data_dir == config.BACKEND_DIR / "elsewhere" / "data"
    assert settings.database_file == config.BACKEND_DIR / "elsewhere" / "data" / "loot-explorer.db"
    assert settings.photo_dir == config.BACKEND_DIR / "elsewhere" / "data" / "photos"


def test_absolute_data_dir_is_kept(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))

    settings = Settings(_env_file=None)

    assert settings.data_dir == tmp_path
