"""The sweep of the photo directory at start (app/catalog/photo_sweep.py): what it deletes and what
it keeps, an empty or missing directory, its failures, which never stop the start, and its log,
which holds counts and no path."""

import uuid
from collections.abc import Callable
from functools import partial
from pathlib import Path

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.catalog.photo_sweep import sweep_photos
from app.config import Settings
from app.main import create_app
from tests.conftest import create_account, db_session
from tests.photos import create_item, jpeg, put_photo
from tests.test_photos import fail_to_unlink
from tests.vectors import account_of

pytestmark = pytest.mark.anyio


def sweep_logs(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        record.getMessage() for record in caplog.records if record.name == "app.catalog.photo_sweep"
    ]


def files_under(directory: Path) -> set[Path]:
    return {path for path in directory.rglob("*") if path.is_file()}


async def account_with_a_photo(
    api: httpx.AsyncClient, db_connection: AsyncConnection, photo_dir: Path
) -> Path:
    """A new account with an item and its photo, and return the photo's file."""
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    assert (await put_photo(api, token, item_id, jpeg(20, 10))).status_code == 200
    account = await account_of(db_connection, token)
    [file] = (photo_dir / str(account.id)).iterdir()
    return file


async def leftovers(
    api: httpx.AsyncClient, db_connection: AsyncConnection, photo_dir: Path
) -> tuple[set[Path], set[Path], list[Path]]:
    """Two accounts with a photo each, then what no row names beside them: a photo and a
    temporary file in the first one's folder, and the folder of an account that no longer exists.
    Returns the named photos, what the sweep must delete, and what it must leave because it is
    no account's folder."""
    named = {await account_with_a_photo(api, db_connection, photo_dir) for _ in range(2)}
    folder = min(named).parent
    orphan = folder / "0123456789abcdef0123456789abcdef.jpg"
    temporary = folder / "fedcba9876543210fedcba9876543210.png.tmp"
    gone = photo_dir / str(uuid.uuid4()) / "0123456789abcdef0123456789abcdef.webp"
    gone.parent.mkdir()
    for path in (orphan, temporary, gone):
        path.write_bytes(b"photo")
    strangers = [
        photo_dir / "notes.txt",
        photo_dir / "lost+found" / "file",
        photo_dir / str(uuid.uuid4()).upper() / "file",
        photo_dir / str(uuid.uuid4()),
    ]
    for path in strangers:
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"")
    return named, {orphan, temporary, gone}, strangers


async def test_the_sweep_deletes_what_no_row_names_and_logs_only_counts(
    api: httpx.AsyncClient,
    app_settings: Settings,
    db_connection: AsyncConnection,
    caplog: pytest.LogCaptureFixture,
) -> None:
    photo_dir = app_settings.photo_dir
    named, unnamed, strangers = await leftovers(api, db_connection, photo_dir)
    [gone] = [path for path in unnamed if path.suffix == ".webp"]

    await sweep_photos(partial(db_session, db_connection), photo_dir)

    assert files_under(photo_dir) == named | set(strangers)
    assert not gone.parent.exists()
    assert sweep_logs(caplog) == ['photo sweep {"photos": 1, "folders": 1, "temporary": 1}']


async def test_the_sweep_keeps_the_original_of_a_blurred_photo(
    api: httpx.AsyncClient,
    app_settings: Settings,
    db_connection: AsyncConnection,
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    response = await put_photo(api, token, item_id, jpeg(20, 10), original=jpeg(30, 10))
    assert response.status_code == 200
    photo_dir = app_settings.photo_dir
    named = files_under(photo_dir)
    assert len(named) == 2

    await sweep_photos(partial(db_session, db_connection), photo_dir)

    assert files_under(photo_dir) == named
    assert sweep_logs(caplog) == []


async def test_the_app_sweeps_at_start_before_it_serves(
    api: httpx.AsyncClient,
    app_settings: Settings,
    db_connection: AsyncConnection,
    caplog: pytest.LogCaptureFixture,
) -> None:
    photo_dir = app_settings.photo_dir
    named, _, strangers = await leftovers(api, db_connection, photo_dir)
    restarted = create_app(app_settings)

    async with restarted.router.lifespan_context(restarted):
        assert files_under(photo_dir) == named | set(strangers)

    assert sweep_logs(caplog) == ['photo sweep {"photos": 1, "folders": 1, "temporary": 1}']


async def test_an_account_folder_with_only_unnamed_photos_keeps_its_folder(
    api: httpx.AsyncClient, app_settings: Settings, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    account = await account_of(db_connection, token)
    folder = app_settings.photo_dir / str(account.id)
    folder.mkdir(parents=True)
    (folder / "0123456789abcdef0123456789abcdef.jpg").write_bytes(b"photo")

    await sweep_photos(partial(db_session, db_connection), app_settings.photo_dir)

    assert folder.is_dir()
    assert list(folder.iterdir()) == []


@pytest.mark.parametrize("exists", [False, True], ids=["missing", "empty"])
async def test_an_empty_or_missing_directory_is_no_error_and_costs_no_query(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, exists: bool
) -> None:
    photo_dir = tmp_path / "data" / "photos"
    if exists:
        photo_dir.mkdir(parents=True)

    def open_session() -> AsyncSession:
        raise AssertionError("The sweep queried the database")

    await sweep_photos(open_session, photo_dir)

    assert photo_dir.is_dir() == exists
    assert sweep_logs(caplog) == []


async def test_a_failed_deletion_stops_no_other_and_is_logged_by_its_type(
    api: httpx.AsyncClient,
    app_settings: Settings,
    db_connection: AsyncConnection,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    photo_dir = app_settings.photo_dir
    named, unnamed, strangers = await leftovers(api, db_connection, photo_dir)
    [gone] = [path for path in unnamed if path.suffix == ".webp"]

    # The files of an account that exists fail; the folder of one that does not still goes.
    monkeypatch.setattr(Path, "unlink", fail_to_unlink)
    await sweep_photos(partial(db_session, db_connection), photo_dir)
    monkeypatch.undo()

    assert files_under(photo_dir) == named | set(strangers) | (unnamed - {gone})
    assert sweep_logs(caplog) == [
        'photo sweep {"photos": 0, "folders": 1, "temporary": 0, "failed": 2, '
        '"errors": ["PermissionError"]}'
    ]


async def test_a_failed_query_does_not_stop_the_start(
    make_settings: Callable[..., Settings], tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # A data directory whose database has no tables, as before the first migration
    settings = make_settings(data_dir=tmp_path / "unmigrated")
    account_folder = settings.photo_dir / str(uuid.uuid4())
    account_folder.mkdir(parents=True)
    photo = account_folder / "0123456789abcdef0123456789abcdef.jpg"
    photo.write_bytes(b"photo")
    app = create_app(settings)

    async with app.router.lifespan_context(app):
        assert photo.exists()

    assert sweep_logs(caplog) == [
        'photo sweep {"photos": 0, "folders": 0, "temporary": 0, "failed": 1, '
        '"errors": ["OperationalError"]}'
    ]
