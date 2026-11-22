import ipaddress
import re
import tomllib
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

import idna
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BACKEND_DIR / ".env"
# The project's file, which holds the app's version, beside the code in the image too
PYPROJECT_FILE = BACKEND_DIR / "pyproject.toml"

# The repository of the app's source, whose tag of each version SOURCE_URL leads to by default
# (docs/adr/0035-releases-and-versions.md). The one place in the backend that names it.
REPOSITORY_URL = "https://github.com/mstrasinskis/loot-explorer"
# The chat model of an instance that sets none, and the model whose tunings a chat model
# without its own runs on (app/llm/tuning.py)
DEFAULT_CHAT_MODEL = "openai/gpt-5.6-luna"
# The model of the chats' thorough mode on an instance that sets none
# (docs/adr/0038-quick-and-thorough-chats.md)
DEFAULT_THOROUGH_CHAT_MODEL = "openai/gpt-6.1-terra"


@lru_cache
def app_version() -> str:
    """The app's version, MAJOR.MINOR.PATCH, which `scripts/release.py` writes into the
    backend's pyproject.toml (docs/adr/0035-releases-and-versions.md)."""
    with PYPROJECT_FILE.open("rb") as file:
        return tomllib.load(file)["project"]["version"]


def default_source_url() -> str:
    """The repository at the tag of this version, `v` and the version."""
    return f"{REPOSITORY_URL}/tree/v{app_version()}"


# The bounds of SIGNUP_PASSWORD. Nothing limits the guesses, so the password must be long, and it
# must fit in the body of POST /api/accounts, which checks the upper bound too.
MIN_SIGNUP_PASSWORD_LENGTH = 16
MAX_SIGNUP_PASSWORD_LENGTH = 128

# How to make an ENCRYPTION_KEY, which the errors about it give
MAKE_ENCRYPTION_KEY = "openssl rand -hex 32"
_ENCRYPTION_KEY = re.compile(r"[0-9a-fA-F]{64}")

# A host name in ASCII: labels of letters, digits and hyphens, 1 to 63 characters, that neither
# begin nor end with a hyphen, with no empty label and so no dot at the end
_HOST_NAME = re.compile(r"(?!-)[a-z0-9-]{1,63}(?<!-)(?:\.(?!-)[a-z0-9-]{1,63}(?<!-))*")
# A last label that makes a browser read the host as an IPv4 address
_NUMERIC_LABEL = re.compile(r"[0-9]+|0x[0-9a-f]*")


def _origin_host(hostname: str, *, bracketed: bool) -> str | None:
    """The host of BASE_URL as a browser writes it in an origin and compares it as a passkey's
    relying party, or None when it is no host name and no IP address.

    A name is in lower case, with each international label in its IDNA form, xn--, as UTS 46
    maps it without transitional processing, as browsers do. An IPv4 address has four decimal
    parts, and an IPv6 address is in brackets, compressed."""
    if bracketed:
        try:
            address = ipaddress.IPv6Address(hostname)
        except ValueError:
            return None
        # A browser refuses a zone, and writes an IPv4-mapped address in hex, which Python doesn't.
        if address.scope_id is not None or address.ipv4_mapped is not None:
            return None
        return f"[{address.compressed}]"
    try:
        host = idna.encode(hostname, uts46=True).decode("ascii")
    except idna.IDNAError:
        return None
    if _NUMERIC_LABEL.fullmatch(host.rpartition(".")[2]):
        try:
            return str(ipaddress.IPv4Address(host))
        except ValueError:
            return None
    return host if _HOST_NAME.fullmatch(host) else None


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
    # OpenRouter model IDs. Nothing lists the models the app accepts, so a wrong ID fails on the
    # first request to it. What the code tunes for the chat model, a prompt and a reasoning
    # effort, is kept by the model's ID beside the call that uses it (app/llm/tuning.py).
    recognition_model: str = "google/gemini-3.5-flash-lite"
    chat_model: str = DEFAULT_CHAT_MODEL
    # The model of the assistant and the Before you buy sessions of an account that chose the
    # thorough mode in Settings, CHAT_MODEL being the quick one's. The same ID as CHAT_MODEL
    # offers no choice (docs/adr/0038-quick-and-thorough-chats.md).
    thorough_chat_model: str = DEFAULT_THOROUGH_CHAT_MODEL
    embedding_model: str = "voyageai/voyage-4-lite"
    transcription_model: str = "openai/gpt-4o-mini-transcribe"
    # The privacy check of the photos, before a recognition and before the photo editor stores
    # one (docs/adr/0026-photo-privacy-check.md). Provisional: no eval round has run on it.
    privacy_model: str = "google/gemini-3.5-flash-lite"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_timeout_seconds: float = Field(default=60, gt=0)
    # The cosine similarity of two functions from which their two items are a pair that the
    # search for replaceable things judges (app/search/replacements.py). A wide net, which
    # decides nothing: the default is where the replaceable eval still found every planted pair
    # on the seed, and no run has measured the judge behind it (docs/backlog.md).
    function_match_threshold: float = Field(default=0.75, ge=0, le=1)
    max_upload_bytes: int = Field(default=8 * 1024 * 1024, gt=0)
    # The largest archive that Import takes (app/archive/), each of its photos within
    # max_upload_bytes: a catalog of a few hundred photos fits well under it.
    max_import_bytes: int = Field(default=512 * 1024 * 1024, gt=0)
    # The requests that call a model that an account may send in a minute, beyond which they get
    # 429 rate_limited (app/request_limit.py): a person's use stays well under, and a script that
    # holds a sign-in spends at that pace at most.
    model_requests_per_minute: int = Field(default=20, gt=0)
    # The address that people open, such as https://loot.example.com: a scheme, a host and a
    # port, with no path (docs/adr/0033-one-image-with-sqlite.md). It is stored as its origin,
    # the one origin that may answer a passkey's ceremony, and its host is the passkeys' relying
    # party, to which every passkey belongs. In development it is the dev server's address.
    base_url: str = "http://localhost:8000"
    # The data directory, which holds the database and the photos
    # (docs/adr/0033-one-image-with-sqlite.md). A relative path is relative to backend/.
    data_dir: Path = Path("data")
    # The built frontend, which the backend serves when this names it (app/frontend.py). Unset,
    # as in development, where the dev server serves the frontend, it serves none. A relative
    # path is relative to backend/.
    static_dir: Path | None = None
    # The port of the image's start (app/start.py), which a host such as Render or Railway sets.
    port: int = Field(default=8000, gt=0, lt=65536)
    # Where the link to the source in Settings leads, which /api/health gives, by default the
    # repository at this version's tag. Whoever runs a changed version sets it to that version's
    # source, as the license's section 13 asks of them (docs/adr/0035-releases-and-versions.md).
    source_url: str = Field(default_factory=default_source_url)
    # The key of the instance, 32 random bytes as 64 hex characters, which wraps each account's
    # key (docs/adr/0034-password-accounts-and-an-instance-key.md). Required: the server does not
    # start without it (app/auth/keys.py). A command that opens no account's content, such as
    # the migrations, needs none.
    encryption_key: SecretStr | None = None
    # The key before a change of ENCRYPTION_KEY: a start wraps the account keys again under the
    # new one, after which the setting is removed.
    encryption_key_previous: SecretStr | None = None
    # The password that POST /api/accounts asks for. Unset, the instance takes its first catalog
    # from anyone who reaches it, and no other (docs/adr/0033-one-image-with-sqlite.md).
    signup_password: SecretStr | None = None
    # With a key, LangSmith traces the assistant's runs into the project, through the endpoint,
    # the EU region by default (docs/adr/0015-langsmith-tracing.md). Unset, nothing is traced.
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str = "loot-explorer"
    langsmith_endpoint: str = "https://eu.api.smith.langchain.com"
    # Whether the app runs its periodic jobs (app/periodic.py) while it runs. The tests turn them
    # off and run a job themselves.
    periodic_jobs: bool = True

    @property
    def database_file(self) -> Path:
        return self.data_dir / "loot-explorer.db"

    @property
    def photo_dir(self) -> Path:
        return self.data_dir / "photos"

    @property
    def passkey_rp_id(self) -> str:
        """The host of BASE_URL, the passkeys' relying party."""
        return urlsplit(self.base_url).hostname or ""

    @field_validator("data_dir", "static_dir")
    @classmethod
    def resolve_directory(cls, value: Path | None) -> Path | None:
        # Relative to backend/, wherever the server starts.
        if value is None or value.is_absolute():
            return value
        return BACKEND_DIR / value

    @field_validator("base_url")
    @classmethod
    def check_base_url(cls, value: str) -> str:
        """The address as its origin, as a browser writes it: the host as `_origin_host()`
        writes it, and the port only when it is not the scheme's own."""
        problem = "must be the address that people open, such as https://loot.example.com"
        try:
            parts = urlsplit(value.strip())
            port = parts.port
        except ValueError:
            raise ValueError(problem) from None
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError(f"{problem}, with http or https and a host")
        if (
            parts.username is not None
            or parts.path not in ("", "/")
            or parts.query
            or parts.fragment
        ):
            # The app's paths begin at the root, such as /api and /assets.
            raise ValueError(f"{problem}, with no path")
        host = _origin_host(parts.hostname, bracketed=parts.netloc.startswith("["))
        if host is None:
            raise ValueError(f"{problem}, with a host that is a domain name or an IP address")
        default_port = 443 if parts.scheme == "https" else 80
        return f"{parts.scheme}://{host}" + (f":{port}" if port not in (None, default_port) else "")

    @field_validator("source_url")
    @classmethod
    def check_source_url(cls, value: str) -> str:
        """An http or https address with a host, which Settings puts in a link as it is, so that
        no other scheme, such as javascript:, ever reaches the link."""
        problem = (
            "must be the address of the app's source, with http or https and a host, such as "
            "https://example.com/loot-explorer"
        )
        address = value.strip()
        try:
            parts = urlsplit(address)
            # Read only for its check: a port that is no number or out of range raises.
            _ = parts.port
        except ValueError:
            raise ValueError(problem) from None
        if (
            parts.scheme not in ("http", "https")
            or not parts.hostname
            or parts.username is not None
            or any(character.isspace() for character in address)
        ):
            raise ValueError(problem)
        return address

    @field_validator("encryption_key", "encryption_key_previous")
    @classmethod
    def check_encryption_key(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and not _ENCRYPTION_KEY.fullmatch(value.get_secret_value()):
            raise ValueError(f"must be 64 hex characters, which `{MAKE_ENCRYPTION_KEY}` makes")
        return value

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


@lru_cache
def get_settings() -> Settings:
    return Settings()
