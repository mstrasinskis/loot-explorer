"""The image's start, `python -m app.start`, and the image's user, whom the server and the
commands run as (app/start.py, app/commands.py, ADR-0033). No test runs the server, a migration,
the ingestion or the backfill: each step is recorded instead."""

import json
import logging
import os
import pwd
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from types import FrameType
from typing import Any

import pytest
from pydantic import ValidationError

from app import start
from app.commands import IMAGE_USER, run_as_image_user
from app.config import Settings
from tests.conftest import TEST_API_KEY, TEST_SIGNUP_PASSWORD

LANGSMITH_KEY = "dummy-langsmith-key"


class Steps:
    """What the start ran, in order, with the result each step gives."""

    def __init__(self, *, migrate: bool = True, ingest: bool = True, backfill: bool = True) -> None:
        self.results = {"migrate": migrate, "ingest": ingest, "backfill": backfill}
        self.ran: list[str] = []
        self.served: dict[str, Any] | None = None
        self.sigterm_handler_at_serve: object = None

    def run_step(self, command: list[str]) -> bool:
        step = {
            tuple(start.MIGRATE): "migrate",
            tuple(start.INGEST): "ingest",
            tuple(start.BACKFILL): "backfill",
        }[tuple(command)]
        self.ran.append(step)
        return self.results[step]

    def serve(self, app: str, **options: Any) -> None:
        self.ran.append("serve")
        self.served = {"app": app, **options}
        self.sigterm_handler_at_serve = signal.getsignal(signal.SIGTERM)


@pytest.fixture
def run_start(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> Callable[..., tuple[int, Steps]]:
    """Run the start on settings that a test gives, or on those that fail as the test makes them
    fail, with its steps recorded."""

    def run(settings: Callable[[], Settings], steps: Steps | None = None) -> tuple[int, Steps]:
        steps = steps or Steps()
        monkeypatch.setattr(start, "load_settings", settings)
        monkeypatch.setattr(start, "run_step", steps.run_step)
        monkeypatch.setattr(start.uvicorn, "run", steps.serve)
        with caplog.at_level(logging.INFO, logger="app.start"):
            return start.main(), steps

    return run


@pytest.fixture
def make_start_settings(make_settings: Callable[..., Settings]) -> Callable[..., Settings]:
    """Build a start's settings, those of make_settings with the test's overrides, checked as
    the start checks those it reads."""

    def build(**overrides: Any) -> Settings:
        values = make_settings().model_dump()
        return start.StartSettings(_env_file=None, **{**values, **overrides})

    return build


def secrets_of_the_tests() -> list[str]:
    return [TEST_API_KEY, TEST_SIGNUP_PASSWORD, LANGSMITH_KEY]


def test_a_start_migrates_ingests_embeds_and_serves_on_its_port(
    make_settings: Callable[..., Settings], run_start: Callable[..., tuple[int, Steps]]
) -> None:
    settings = make_settings(port=8123)

    status, steps = run_start(lambda: settings)

    assert status == 0
    assert steps.ran == ["migrate", "ingest", "backfill", "serve"]
    assert steps.served == {
        "app": "app.main:create_app",
        "factory": True,
        "host": "0.0.0.0",
        "port": 8123,
        "access_log": False,
        "log_level": "info",
    }


def test_the_steps_run_the_backends_own_migrations_ingestion_and_backfill() -> None:
    assert start.MIGRATE[1:3] == ["-m", "alembic"]
    assert start.MIGRATE[-2:] == ["upgrade", "head"]
    assert Path(start.MIGRATE[4]) == start.BACKEND_DIR / "alembic.ini"
    assert start.INGEST[1:] == ["-m", "app.knowledge.ingest"]
    # Every account, and only what has no current vector
    assert start.BACKFILL[1:] == ["-m", "app.search.backfill"]


def test_a_failed_migration_stops_the_start(
    make_settings: Callable[..., Settings],
    run_start: Callable[..., tuple[int, Steps]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    status, steps = run_start(make_settings, Steps(migrate=False))

    assert status == 1
    assert steps.ran == ["migrate"]
    assert "the migrations failed" in caplog.text


def test_a_failed_ingestion_still_serves_and_says_the_knowledge_base_is_behind(
    make_settings: Callable[..., Settings],
    run_start: Callable[..., tuple[int, Steps]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    status, steps = run_start(make_settings, Steps(ingest=False))

    assert status == 0
    assert steps.ran == ["migrate", "ingest", "backfill", "serve"]
    [warning] = [record for record in caplog.records if record.levelno == logging.WARNING]
    assert "knowledge base is behind" in warning.getMessage()


def test_a_failed_backfill_still_serves_and_says_why_things_may_not_be_found(
    make_settings: Callable[..., Settings],
    run_start: Callable[..., tuple[int, Steps]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    status, steps = run_start(make_settings, Steps(backfill=False))

    assert status == 0
    assert steps.ran == ["migrate", "ingest", "backfill", "serve"]
    [warning] = [record for record in caplog.records if record.levelno == logging.WARNING]
    assert "the backfill failed" in warning.getMessage()


def test_a_start_names_the_settings_in_effect_without_a_secret(
    make_settings: Callable[..., Settings],
    run_start: Callable[..., tuple[int, Steps]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    settings = make_settings(
        base_url="https://Loot.Example.com/",
        langsmith_api_key=LANGSMITH_KEY,
        port=8123,
        source_url="https://example.com/loot-explorer-fork",
    )

    run_start(lambda: settings)

    [line] = [r.getMessage() for r in caplog.records if r.getMessage().startswith("settings ")]
    logged = json.loads(line.removeprefix("settings "))
    assert logged == start.settings_in_effect(settings)
    assert logged["base_url"] == "https://loot.example.com"
    assert logged["data_dir"] == str(settings.data_dir)
    assert logged["port"] == 8123
    assert logged["source_url"] == "https://example.com/loot-explorer-fork"
    assert logged["chat_model"] == settings.chat_model
    assert logged["thorough_chat_model"] == settings.thorough_chat_model
    assert logged["background_blur_model"] == "isnet-768"
    assert (logged["log_level"], logged["log_format"]) == ("info", "json")
    assert (logged["signup_password"], logged["tracing"]) == (True, True)
    for secret in secrets_of_the_tests():
        assert secret not in caplog.text


def test_the_settings_in_effect_say_only_whether_a_secret_is_set(
    make_settings: Callable[..., Settings],
) -> None:
    logged = start.settings_in_effect(make_settings(signup_password=None))

    assert (logged["signup_password"], logged["tracing"]) == (False, False)
    assert "openrouter_api_key" not in logged


def errors_logged(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [record.getMessage() for record in caplog.records if record.levelno == logging.ERROR]


def test_a_start_without_an_openrouter_key_stops(
    make_start_settings: Callable[..., Settings],
    run_start: Callable[..., tuple[int, Steps]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    status, steps = run_start(lambda: make_start_settings(openrouter_api_key=None))

    assert status == 1
    assert steps.ran == []
    assert "OPENROUTER_API_KEY is not set" in caplog.text


def test_a_start_names_every_wrong_setting_and_missing_key_without_a_value(
    make_start_settings: Callable[..., Settings],
    run_start: Callable[..., tuple[int, Steps]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    status, steps = run_start(
        lambda: make_start_settings(
            openrouter_api_key=None,
            base_url="ftp://loot.example.com",
            source_url="javascript:alert(1)",
        )
    )

    assert status == 1
    assert steps.ran == []
    assert errors_logged(caplog)[:-1] == [
        f"OPENROUTER_API_KEY {start.REQUIRED_KEYS['openrouter_api_key']}",
        "BASE_URL must be the address that people open, such as https://loot.example.com, "
        "with http or https and a host",
        "SOURCE_URL must be the address of the app's source, with http or https and a host, "
        "such as https://example.com/loot-explorer",
    ]
    assert errors_logged(caplog)[-1].endswith("a setting is missing or wrong.")
    assert "ftp://" not in caplog.text
    assert "javascript:" not in caplog.text


def test_a_start_reads_its_settings_from_the_environment_with_the_openrouter_key_required(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Not backend/.env, which no test reads. pytest types setitem()'s mapping by the one item,
    # which a TypedDict is not.
    monkeypatch.setitem(start.StartSettings.model_config, "env_file", None)  # ty: ignore[invalid-argument-type]
    monkeypatch.setenv("DATA_DIR", str(tmp_path))

    with pytest.raises(ValidationError) as error:
        start.load_settings()

    assert [problem["loc"] for problem in error.value.errors()] == [("openrouter_api_key",)]
    monkeypatch.setenv("OPENROUTER_API_KEY", TEST_API_KEY)
    assert start.load_settings().data_dir == tmp_path


def test_a_stop_during_a_step_ends_the_steps_process_and_the_start(
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    pid_file = tmp_path / "step.pid"
    # A migration that writes its process's ID once it runs, and would run for a minute
    slow_step = [
        sys.executable,
        "-c",
        "import os, sys, time; open(sys.argv[1], 'w').write(str(os.getpid())); time.sleep(60)",
        str(pid_file),
    ]
    served: list[object] = []
    monkeypatch.setattr(start, "MIGRATE", slow_step)
    monkeypatch.setattr(start, "load_settings", make_settings)
    monkeypatch.setattr(start.uvicorn, "run", lambda *args, **kwargs: served.append(args))

    def reached_the_test(signum: int, frame: FrameType | None) -> None:
        raise AssertionError("the SIGTERM reached the test, not the start")

    def stop_the_start_once_the_step_runs() -> None:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and not (pid_file.exists() and pid_file.read_text()):
            time.sleep(0.01)
        # To the main thread, where the start waits for the step, as in the image's process
        signal.pthread_kill(threading.main_thread().ident or 0, signal.SIGTERM)

    test_handler = signal.signal(signal.SIGTERM, reached_the_test)
    try:
        stopper = threading.Thread(target=stop_the_start_once_the_step_runs, daemon=True)
        stopper.start()
        began = time.monotonic()
        with caplog.at_level(logging.INFO, logger="app.start"):
            status = start.main()
        took = time.monotonic() - began
        stopper.join()
        handler_after = signal.getsignal(signal.SIGTERM)
    finally:
        signal.signal(signal.SIGTERM, test_handler)

    assert status == start.STOPPED == 143
    assert took < 10
    assert served == []
    assert "the start was stopped" in caplog.text
    # The step's process ended, and the start waited for it.
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid_file.read_text()), 0)
    assert handler_after is reached_the_test


def test_the_start_gives_sigterm_back_before_it_serves(
    make_settings: Callable[..., Settings], run_start: Callable[..., tuple[int, Steps]]
) -> None:
    before = signal.getsignal(signal.SIGTERM)

    status, steps = run_start(make_settings)

    assert status == 0
    assert steps.sigterm_handler_at_serve is before
    assert signal.getsignal(signal.SIGTERM) is before


def test_the_start_gives_the_server_the_processs_default_for_sigterm(
    make_settings: Callable[..., Settings], run_start: Callable[..., tuple[int, Steps]]
) -> None:
    # As `python -m app.start` sets it before its imports
    before = signal.signal(signal.SIGTERM, start.stop_while_loading)
    try:
        status, steps = run_start(make_settings)
    finally:
        signal.signal(signal.SIGTERM, before)

    assert status == 0
    assert steps.sigterm_handler_at_serve is signal.SIG_DFL


def test_a_stop_while_the_start_loads_its_modules_ends_it_at_once(tmp_path: Path) -> None:
    loading = tmp_path / "loading"
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    # A uvicorn that the start loads among its modules, which says so, then takes a minute
    (stubs / "uvicorn.py").write_text(
        f"import pathlib, time\npathlib.Path({str(loading)!r}).touch()\ntime.sleep(60)\n"
    )
    environment = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join(filter(None, [str(stubs), os.environ.get("PYTHONPATH")])),
        # Should the start get past its imports all the same, it stops at its settings.
        "BASE_URL": "not-an-address",
        "DATA_DIR": str(tmp_path / "data"),
    }
    with subprocess.Popen(
        [sys.executable, "-m", "app.start"],
        cwd=start.BACKEND_DIR,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as process:
        try:
            deadline = time.monotonic() + 30
            while not loading.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.01)
            assert loading.exists(), process.communicate(timeout=10)
            process.send_signal(signal.SIGTERM)
            began = time.monotonic()
            output, errors = process.communicate(timeout=10)
            took = time.monotonic() - began
        finally:
            process.kill()

    assert process.returncode == start.STOPPED
    assert took < 5
    assert output == ""
    assert f"INFO:     app.start {start.STOPPED_MESSAGE}\n" in errors
    assert "Traceback" not in errors
    assert not (tmp_path / "data").exists()


def test_outside_the_image_the_process_keeps_its_user(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def refuse(*args: object) -> None:
        raise AssertionError("no user change outside the image")

    monkeypatch.setattr(os, "setuid", refuse)
    monkeypatch.setattr(os, "lchown", refuse)

    # Not root
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    run_as_image_user(tmp_path / "data")
    # Root, in a system without the image's user
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(pwd, "getpwnam", lambda name: (_ for _ in ()).throw(KeyError(name)))
    run_as_image_user(tmp_path / "data")

    assert not (tmp_path / "data").exists()


def test_as_root_in_the_image_the_data_goes_to_the_images_user_before_the_process_does(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    data_dir = tmp_path / "data"
    (data_dir / "photos" / "account").mkdir(parents=True)
    (data_dir / "loot-explorer.db").write_bytes(b"")
    (data_dir / "photos" / "account" / "photo").write_bytes(b"")
    image_user = pwd.struct_passwd(
        (IMAGE_USER, "x", os.getuid() + 1, os.getgid() + 1, "", "/", "/bin/sh")
    )
    calls: list[tuple[str, object]] = []
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(pwd, "getpwnam", lambda name: image_user)
    monkeypatch.setattr(os, "lchown", lambda path, uid, gid: calls.append(("lchown", Path(path))))
    monkeypatch.setattr(os, "setgroups", lambda groups: calls.append(("setgroups", groups)))
    monkeypatch.setattr(os, "setgid", lambda gid: calls.append(("setgid", gid)))
    monkeypatch.setattr(os, "setuid", lambda uid: calls.append(("setuid", uid)))

    run_as_image_user(data_dir)

    owned = {path for call, path in calls if call == "lchown"}
    assert owned == {data_dir, *data_dir.rglob("*")}
    assert calls[-3:] == [
        ("setgroups", []),
        ("setgid", image_user.pw_gid),
        ("setuid", image_user.pw_uid),
    ]


def test_a_file_that_the_server_removes_meanwhile_stops_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A command such as the backup runs while the server writes, and a photo's temporary file
    is renamed between the listing and its owner's change."""
    data_dir = tmp_path / "data"
    (data_dir / "photos" / "account").mkdir(parents=True)
    temporary = data_dir / "photos" / "account" / "photo.jpg.tmp"
    temporary.write_bytes(b"")
    (data_dir / "loot-explorer.db").write_bytes(b"")
    image_user = pwd.struct_passwd(
        (IMAGE_USER, "x", os.getuid() + 1, os.getgid() + 1, "", "/", "/bin/sh")
    )
    owned: list[Path] = []
    dropped: list[int] = []

    def lchown(path: Path, uid: int, gid: int) -> None:
        if Path(path) == temporary:
            raise FileNotFoundError(2, "No such file or directory")
        owned.append(Path(path))

    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(pwd, "getpwnam", lambda name: image_user)
    monkeypatch.setattr(os, "lchown", lchown)
    monkeypatch.setattr(os, "setgroups", lambda groups: None)
    monkeypatch.setattr(os, "setgid", lambda gid: None)
    monkeypatch.setattr(os, "setuid", dropped.append)

    run_as_image_user(data_dir)

    assert set(owned) == {data_dir, *data_dir.rglob("*")} - {temporary}
    assert dropped == [image_user.pw_uid]
