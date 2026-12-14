"""The log's level and the form of its fields, LOG_LEVEL and LOG_FORMAT, app/log_format.py."""

import io
import json
import logging
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from app.auth.tokens import REDACT_TOKENS
from app.background_blur.model_files import graph_file
from app.background_blur.service import BACKEND_DIR
from app.config import Settings
from app.log_format import PLAIN_FIELDS, plain_fields, set_format
from app.main import configure_logging, create_app
from tests.background_blur import worker_command, write_model_files

SECRET = "loot_" + "ab" * 16


@pytest.fixture(autouse=True)
def default_logging() -> Iterator[None]:
    """The app's log as the tests' settings have it, after each test."""
    yield
    configure_logging()


def test_plain_fields_write_a_json_object_as_key_value_pairs() -> None:
    fields = {
        "method": "GET",
        "path": "/api/items",
        "status": 200,
        "model": None,
        "opens_item": True,
        "reason": "two words",
        "query": 'a "quote"',
        "pair": "a=b",
        "errors": ["OSError"],
        "empty": "",
    }

    assert plain_fields(json.dumps(fields)) == (
        'method=GET path=/api/items status=200 model=null opens_item=true reason="two words" '
        'query="a \\"quote\\"" pair="a=b" errors=["OSError"] empty=""'
    )


@pytest.mark.parametrize("text", ["a sentence", "{not json", "[1, 2]", "", '{"a": 1} after'])
def test_plain_fields_leave_what_is_no_json_object(text: str) -> None:
    assert plain_fields(text) == text


def written(handler_format: str, *args: object, message: str = "request %s") -> str:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s %(message)s"))
    handler.addFilter(REDACT_TOKENS)
    set_format(handler, "plain" if handler_format == "plain" else "json")
    logger = logging.getLogger(f"test.log_format.{handler_format}")
    logger.propagate = False
    logger.addHandler(handler)
    try:
        logger.warning(message, *args)
    finally:
        logger.removeHandler(handler)
    return stream.getvalue()


def test_a_plain_line_writes_the_fields_and_keeps_the_secrets_out() -> None:
    fields = json.dumps({"status": 401, "token": SECRET})

    assert written("plain", fields) == (
        "WARNING:     test.log_format.plain request status=401 token=loot_<redacted>\n"
    )
    assert written("json", fields) == (
        'WARNING:     test.log_format.json request {"status": 401, "token": "loot_<redacted>"}\n'
    )
    assert written("plain", message="no fields") == (
        "WARNING:     test.log_format.plain no fields\n"
    )


def test_configure_logging_sets_the_level_and_the_format_again_on_each_call() -> None:
    app_logger = logging.getLogger("app")

    configure_logging("warning", "plain")

    assert app_logger.level == logging.WARNING
    for handler in app_logger.handlers:
        assert handler.filters[0] is PLAIN_FIELDS

    configure_logging()

    assert app_logger.level == logging.INFO
    for handler in app_logger.handlers:
        assert PLAIN_FIELDS not in handler.filters


def test_the_app_logs_at_the_level_and_in_the_format_of_its_settings(
    make_settings: Callable[..., Settings],
) -> None:
    create_app(make_settings(log_level="error", log_format="plain"))

    app_logger = logging.getLogger("app")
    assert app_logger.level == logging.ERROR
    assert all(handler.filters[0] is PLAIN_FIELDS for handler in app_logger.handlers)


def test_the_settings_refuse_another_level_or_format(
    make_settings: Callable[..., Settings],
) -> None:
    with pytest.raises(ValueError, match="log_level"):
        make_settings(log_level="verbose")
    with pytest.raises(ValueError, match="log_format"):
        make_settings(log_format="xml")


def test_the_worker_writes_at_the_level_and_in_the_format_it_is_given(tmp_path: Path) -> None:
    graph = write_model_files(tmp_path / "models") / graph_file("isnet-768")

    def stderr_of(*options: str) -> str:
        # An input closed at once, after which the worker exits
        done = subprocess.run(
            [*worker_command(), *options, str(graph)],
            input=b"",
            capture_output=True,
            cwd=BACKEND_DIR,
            timeout=60,
            check=False,
        )
        assert done.returncode == 0, done.stderr
        return done.stderr.decode()

    plain = stderr_of("--log-format=plain")
    assert "background blur worker ready model=" in plain
    assert "background blur worker exits reason=" in plain
    assert 'background blur worker ready {"model": ' in stderr_of()
    assert "background blur worker" not in stderr_of("--log-level=warning")
