from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy import make_url

from app.accounts.schemas import MAX_SIGNUP_PASSWORD_LENGTH, MIN_SIGNUP_PASSWORD_LENGTH
from app.llm.model_catalog import (
    CHAT_MODELS,
    DEFAULT_CHAT_MODEL,
    DEFAULT_EMBEDDING_MODEL,
    EMBEDDING_MODELS,
)
from app.recognition.model_catalog import DEFAULT_RECOGNITION_MODEL, RECOGNITION_MODELS

BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    """Configuration from environment variables and `backend/.env`.

    Environment variables win over the file. Empty values count as unset, so a
    copy of `.env.example` falls back to the defaults below.
    """

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        # A validation error never echoes a value, which could be a secret.
        hide_input_in_errors=True,
    )

    openrouter_api_key: SecretStr | None = None
    recognition_model: str = DEFAULT_RECOGNITION_MODEL
    chat_model: str = DEFAULT_CHAT_MODEL
    embedding_model: str = DEFAULT_EMBEDDING_MODEL
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_timeout_seconds: float = Field(default=60, gt=0)
    # The limit the browser client enforced before Stage 1 moved recognition here.
    max_upload_bytes: int = Field(default=8 * 1024 * 1024, gt=0)
    cors_allowed_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]
    # The password comes from POSTGRES_PASSWORD, which Compose reads too. So the URL holds no
    # secret and may appear in docs and errors.
    database_url: str = "postgresql+asyncpg://loot_explorer@127.0.0.1:5432/loot_explorer"
    postgres_password: SecretStr | None = None
    photo_dir: Path = Path("data/photos")
    # From Stage 7: the photos as files in PHOTO_DIR, or as objects in a private bucket of
    # Supabase Storage, which the three settings below reach.
    photo_store: Literal["directory", "supabase"] = "directory"
    supabase_url: str | None = None
    supabase_secret_key: SecretStr | None = None
    supabase_storage_bucket: str = "loot"
    # The password that POST /api/accounts asks for. Unset, anyone who reaches the API can sign
    # up, as on the author's machine and in the tests.
    signup_password: SecretStr | None = None
    # With a key, LangSmith traces the assistant's runs into the project, through the endpoint,
    # the EU region by default (docs/adr/0015-langsmith-tracing.md). Unset, nothing is traced.
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str = "loot-explorer"
    langsmith_endpoint: str = "https://eu.api.smith.langchain.com"

    @field_validator("recognition_model")
    @classmethod
    def check_known_model(cls, value: str) -> str:
        # Fails at startup rather than on the first recognition request.
        if value not in RECOGNITION_MODELS:
            raise ValueError("must be a model listed in app/recognition/model_catalog.py")
        return value

    @field_validator("chat_model")
    @classmethod
    def check_known_chat_model(cls, value: str) -> str:
        if value not in CHAT_MODELS:
            raise ValueError("must be a model listed in app/llm/model_catalog.py")
        return value

    @field_validator("embedding_model")
    @classmethod
    def check_known_embedding_model(cls, value: str) -> str:
        if value not in EMBEDDING_MODELS:
            raise ValueError("must be a model listed in app/llm/model_catalog.py")
        return value

    @field_validator("database_url")
    @classmethod
    def check_no_password(cls, value: str) -> str:
        if make_url(value).password is not None:
            raise ValueError("must not hold a password. Set POSTGRES_PASSWORD instead.")
        return value

    @field_validator("photo_dir")
    @classmethod
    def resolve_photo_dir(cls, value: Path) -> Path:
        # Relative to backend/, wherever the server starts.
        return value if value.is_absolute() else BACKEND_DIR / value

    @field_validator("supabase_url")
    @classmethod
    def strip_trailing_slash(cls, value: str | None) -> str | None:
        # The photo store appends its paths to the URL.
        return None if value is None else value.rstrip("/")

    @field_validator("signup_password")
    @classmethod
    def check_signup_password(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        password = value.get_secret_value()
        if not MIN_SIGNUP_PASSWORD_LENGTH <= len(password) <= MAX_SIGNUP_PASSWORD_LENGTH:
            raise ValueError(
                f"must be {MIN_SIGNUP_PASSWORD_LENGTH} to {MAX_SIGNUP_PASSWORD_LENGTH} characters"
            )
        # The frontend trims what the user enters, so such a password would never match.
        if password != password.strip():
            raise ValueError("must not start or end with whitespace")
        try:
            password.encode()
        except UnicodeEncodeError:
            # Bytes of the environment that are not UTF-8, which no request can match. The error's
            # own message would quote a character of the password.
            raise ValueError("must be UTF-8 text") from None
        return value

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
