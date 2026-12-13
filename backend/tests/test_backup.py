"""The backup of a running instance, app/backup.py: a consistent copy of the database and the
photos, the photos linked, a write that waits for its lock, the swap of a copy for the one before,
a failed run that leaves that one as it was, the places it refuses, and the copy restored and
started through the app."""

import errno
import os
import shutil
import sqlite3
import threading
import time
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from anyio import to_thread
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app import backup
from app.config import Settings
from app.main import create_app
from evals.authenticator import FakeAuthenticator
from tests.commands import run_on
from tests.conftest import bearer, create_account, new_name
from tests.helpers import CLIENT_HEADERS, LOCAL_URL, signed_in_secret
from tests.items import ITEM, list_items, new_id, put_item
from tests.passkeys import sign_in_with
from tests.photos import create_item, get_photo, jpeg, put_photo
from tests.vectors import account_of

pytestmark = pytest.mark.anyio


def run_backup(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    engine: AsyncEngine,
    argv: list[str] | None = None,
) -> int:
    run_on(monkeypatch, backup, settings, engine, argv or [], "")
    return backup.main()


def rows(database: Path, query: str) -> list[tuple[Any, ...]]:
    with closing(sqlite3.connect(database)) as connection:
        return connection.execute(query).fetchall()


def files_under(directory: Path) -> dict[str, bytes]:
    """Each file under `directory` by its path from there, with its bytes."""
    return {
        str(path.relative_to(directory)): path.read_bytes()
        for path in directory.rglob("*")
        if path.is_file()
    }


async def account_with_a_photo(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    settings: Settings,
    name: str,
    authenticator: FakeAuthenticator | None = None,
) -> tuple[str, str, Path]:
    """A new account, with its passkey in `authenticator` if one is given, and an item with its
    photo: the sign-in's secret, the item's ID and the photo's file."""
    token = await create_account(api, name, authenticator)
    item_id, _ = await create_item(api, token)
    assert (await put_photo(api, token, item_id, jpeg(20, 10))).status_code == 200
    account = await account_of(db_connection, token)
    [photo] = (settings.photo_dir / str(account.id)).iterdir()
    return token, item_id, photo


@pytest.mark.parametrize("elsewhere", [False, True])
async def test_the_copy_opens_and_holds_the_accounts_items_and_photos(
    api: httpx.AsyncClient,
    app_settings: Settings,
    db_connection: AsyncConnection,
    db_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    elsewhere: bool,
) -> None:
    names = [new_name(), new_name()]
    token, _, photo = await account_with_a_photo(api, db_connection, app_settings, names[0])
    other = await create_account(api, names[1])
    assert (await put_item(api, other, new_id(), ITEM)).status_code == 201
    target = tmp_path / "copies" / "latest" if elsewhere else app_settings.data_dir / "backup"

    assert run_backup(monkeypatch, app_settings, db_engine, [str(target)] if elsewhere else []) == 0

    output = capsys.readouterr()
    assert output.out == f"Wrote a copy of the data directory to {target}.\n"
    assert output.err == ""
    account = await account_of(db_connection, token)
    for private in (*names, str(account.id), account.id.hex, photo.name):
        assert private not in output.out
    assert sorted(entry.name for entry in target.iterdir()) == ["loot-explorer.db", "photos"]
    database = target / "loot-explorer.db"
    assert rows(database, "PRAGMA integrity_check") == [("ok",)]
    assert sorted(name for (name,) in rows(database, "SELECT name FROM accounts")) == sorted(names)
    assert rows(database, "SELECT count(*), count(photo_file) FROM items") == [(2, 1)]
    assert rows(database, "SELECT photo_file FROM items WHERE photo_file IS NOT NULL") == [
        (photo.name,)
    ]
    # The knowledge base and the rest of the schema come along.
    assert rows(
        database, "SELECT count(*) FROM sqlite_master WHERE name = 'knowledge_chunks_fts'"
    ) == [(1,)]
    assert files_under(target / "photos") == {f"{account.id}/{photo.name}": photo.read_bytes()}
    assert not target.with_name(f"{target.name}.tmp").exists()


async def test_the_photos_are_linked_and_outlive_their_deletion_without_temporary_files(
    api: httpx.AsyncClient,
    app_settings: Settings,
    db_connection: AsyncConnection,
    db_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token, item_id, photo = await account_with_a_photo(api, db_connection, app_settings, new_name())
    content = photo.read_bytes()
    temporary = photo.parent / "0123456789abcdef0123456789abcdef.jpg.tmp"
    temporary.write_bytes(b"half a photo")

    assert run_backup(monkeypatch, app_settings, db_engine) == 0

    copy = app_settings.data_dir / "backup" / "photos" / photo.parent.name
    assert sorted(entry.name for entry in copy.iterdir()) == [photo.name]
    assert (copy / photo.name).samefile(photo)
    assert photo.stat().st_nlink == 2
    response = await api.delete(f"/api/items/{item_id}", headers=bearer(token))
    assert response.status_code == 204
    assert not photo.exists()
    assert (copy / photo.name).read_bytes() == content


async def test_a_photo_is_copied_where_a_link_fails(
    api: httpx.AsyncClient,
    app_settings: Settings,
    db_connection: AsyncConnection,
    db_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, _, photo = await account_with_a_photo(api, db_connection, app_settings, new_name())

    def other_file_system(source: Path, copy: Path) -> None:
        raise OSError(errno.EXDEV, "Invalid cross-device link")

    monkeypatch.setattr(os, "link", other_file_system)

    assert run_backup(monkeypatch, app_settings, db_engine) == 0

    copy = app_settings.data_dir / "backup" / "photos" / photo.parent.name / photo.name
    assert copy.read_bytes() == photo.read_bytes()
    assert not copy.samefile(photo)


async def test_the_copy_is_the_database_as_it_stood_under_the_lock(
    api: httpx.AsyncClient,
    app_settings: Settings,
    db_connection: AsyncConnection,
    db_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The lock ends before the database is copied, and a commit while it is copied changes
    nothing in the copy."""
    _, _, photo = await account_with_a_photo(api, db_connection, app_settings, new_name())
    copy_database = backup._copy_database

    def copy_while_the_app_writes(snapshot: sqlite3.Connection, copy: Path) -> None:
        # Commits at once: nothing holds the write lock any more.
        with closing(sqlite3.connect(app_settings.database_file, timeout=0)) as connection:
            connection.execute("DELETE FROM items")
            connection.commit()
        copy_database(snapshot, copy)

    monkeypatch.setattr(backup, "_copy_database", copy_while_the_app_writes)

    assert run_backup(monkeypatch, app_settings, db_engine) == 0

    assert rows(app_settings.database_file, "SELECT count(*) FROM items") == [(0,)]
    copy = app_settings.data_dir / "backup" / "loot-explorer.db"
    assert rows(copy, "SELECT photo_file FROM items") == [(photo.name,)]
    assert rows(copy, "PRAGMA journal_mode") == [("delete",)]


async def test_a_write_that_waits_for_the_lock_leaves_its_photo_out_of_the_copied_rows(
    api: httpx.AsyncClient,
    app_settings: Settings,
    db_connection: AsyncConnection,
    db_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A photo replaced while the backup holds the lock: the new file is written first, and its
    commit waits. The copy names the old photo, which it holds, and holds the new one, which no
    row of it names."""
    token, item_id, first = await account_with_a_photo(api, db_connection, app_settings, new_name())
    content = first.read_bytes()
    folder = first.parent
    locked = threading.Event()
    link_photos = backup._link_photos
    calls = 0

    def link_while_a_write_waits(photo_dir: Path, copy_dir: Path) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            # Under the lock: until the replacement's photo is in place
            locked.set()
            deadline = time.monotonic() + 4
            while time.monotonic() < deadline and not [
                path
                for path in folder.iterdir()
                if path != first and not path.name.endswith(".tmp")
            ]:
                time.sleep(0.01)
        link_photos(photo_dir, copy_dir)

    monkeypatch.setattr(backup, "_link_photos", link_while_a_write_waits)
    run_on(monkeypatch, backup, app_settings, db_engine, [], "")
    results: dict[str, object] = {}

    async def run() -> None:
        results["status"] = await to_thread.run_sync(backup.main)

    async def replace_the_photo() -> None:
        await to_thread.run_sync(locked.wait, 5)
        results["response"] = await put_photo(api, token, item_id, jpeg(30, 10))

    async with anyio.create_task_group() as group:
        group.start_soon(run)
        group.start_soon(replace_the_photo)

    assert results["status"] == 0
    response = results["response"]
    assert isinstance(response, httpx.Response)
    assert response.status_code == 200
    [second] = folder.iterdir()
    assert second != first
    copy = app_settings.data_dir / "backup"
    assert rows(copy / "loot-explorer.db", "SELECT photo_file FROM items") == [(first.name,)]
    assert files_under(copy / "photos") == {
        f"{folder.name}/{first.name}": content,
        f"{folder.name}/{second.name}": second.read_bytes(),
    }


async def test_the_restored_copy_starts_and_its_sweep_deletes_the_photo_no_row_names(
    api: httpx.AsyncClient,
    app_settings: Settings,
    db_connection: AsyncConnection,
    db_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    passkey = FakeAuthenticator()
    _, item_id, photo = await account_with_a_photo(
        api, db_connection, app_settings, new_name(), passkey
    )
    # As a write that waited for the lock leaves it
    orphan = photo.parent / "0123456789abcdef0123456789abcdef.jpg"
    orphan.write_bytes(b"a photo whose commit came after the copy")
    assert run_backup(monkeypatch, app_settings, db_engine) == 0
    restored_dir = app_settings.data_dir.parent / "restored"
    shutil.copytree(app_settings.data_dir / "backup", restored_dir)
    restored = create_app(make_settings(data_dir=restored_dir))

    async with (
        restored.router.lifespan_context(restored),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=restored),
            base_url=LOCAL_URL,
            headers=CLIENT_HEADERS,
        ) as client,
    ):
        response = await sign_in_with(client, passkey)
        assert response.status_code == 201
        secret = signed_in_secret(response)
        items = await list_items(client, secret)
        restored_photo = await get_photo(client, secret, item_id)

    assert [item["id"] for item in items] == [item_id]
    assert restored_photo.status_code == 200
    assert restored_photo.content == photo.read_bytes()
    assert sorted(
        path.name for path in (restored_dir / "photos" / photo.parent.name).iterdir()
    ) == [photo.name]


@pytest.mark.parametrize("leftover", [None, "built", "moved aside"])
async def test_a_failed_run_leaves_the_copy_before_it_as_it_was(
    api: httpx.AsyncClient,
    app_settings: Settings,
    db_connection: AsyncConnection,
    db_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    leftover: str | None,
) -> None:
    """Whether or not a run before it stopped halfway: with a copy half built, or between the
    swap's renames."""
    token, _, _ = await account_with_a_photo(api, db_connection, app_settings, new_name())
    assert run_backup(monkeypatch, app_settings, db_engine) == 0
    target = app_settings.data_dir / "backup"
    before = files_under(target)
    built, old = target.with_name("backup.tmp"), target.with_name("backup.old")
    if leftover == "built":
        (built / "photos").mkdir(parents=True)
        (built / "loot-explorer.db").write_bytes(b"half a database")
    elif leftover == "moved aside":
        target.rename(old)
    assert (await put_item(api, token, new_id(), ITEM)).status_code == 201
    capsys.readouterr()
    copy_database = backup._copy_database

    def fail(snapshot: sqlite3.Connection, copy: Path) -> None:
        # The online backup refuses a file in its way that is no database.
        copy.write_bytes(b"in the way")
        copy_database(snapshot, copy)

    monkeypatch.setattr(backup, "_copy_database", fail)

    assert run_backup(monkeypatch, app_settings, db_engine) == 1

    assert capsys.readouterr() == (
        "",
        "The database failed, so the backup stopped: SQLITE_NOTADB\n",
    )
    assert files_under(target) == before
    assert rows(target / "loot-explorer.db", "SELECT count(*) FROM items") == [(1,)]
    assert not built.exists()
    assert not old.exists()


async def test_a_second_run_swaps_its_copy_in_for_the_first(
    api: httpx.AsyncClient,
    app_settings: Settings,
    db_connection: AsyncConnection,
    db_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token, item_id, first = await account_with_a_photo(api, db_connection, app_settings, new_name())
    assert run_backup(monkeypatch, app_settings, db_engine) == 0
    assert (await put_photo(api, token, item_id, jpeg(30, 10))).status_code == 200
    assert (await put_item(api, token, new_id(), ITEM)).status_code == 201
    [second] = first.parent.iterdir()
    target = app_settings.data_dir / "backup"
    # A copy half built by a run that stopped, and what Finder leaves in a folder it showed
    (target.with_name("backup.tmp") / "photos").mkdir(parents=True)
    (target / ".DS_Store").write_bytes(b"")

    assert run_backup(monkeypatch, app_settings, db_engine) == 0

    assert not target.with_name("backup.tmp").exists()
    assert not target.with_name("backup.old").exists()
    assert rows(target / "loot-explorer.db", "SELECT count(*) FROM items") == [(2,)]
    assert files_under(target) == {
        "loot-explorer.db": (target / "loot-explorer.db").read_bytes(),
        f"photos/{first.parent.name}/{second.name}": second.read_bytes(),
    }


@pytest.mark.parametrize("place", ["data", "around the data", "among the photos", "a folder"])
async def test_a_place_that_is_not_a_copy_is_refused_and_left_as_it_was(
    app_settings: Settings,
    db_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    place: str,
) -> None:
    data_dir = app_settings.data_dir
    folder = tmp_path / "documents"
    (folder / "letter.txt").parent.mkdir()
    (folder / "letter.txt").write_text("Dear")
    target = {
        "data": data_dir,
        "around the data": data_dir.parent,
        "among the photos": app_settings.photo_dir / "copy",
        "a folder": folder,
    }[place]
    before = files_under(tmp_path)

    assert run_backup(monkeypatch, app_settings, db_engine, [str(target)]) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert str(target) in output.err
    assert files_under(tmp_path) == before
    assert not target.with_name(f"{target.name}.tmp").exists()


async def test_without_a_database_nothing_is_backed_up_or_created(
    db_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    settings = make_settings(data_dir=tmp_path / "empty")
    settings.data_dir.mkdir()

    assert run_backup(monkeypatch, settings, db_engine) == 1

    assert capsys.readouterr().err == (
        "The data directory holds no database, so there is nothing to back up.\n"
    )
    assert list(settings.data_dir.iterdir()) == []


async def test_a_file_that_fails_is_reported_without_its_path(
    api: httpx.AsyncClient,
    app_settings: Settings,
    db_connection: AsyncConnection,
    db_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    await account_with_a_photo(api, db_connection, app_settings, new_name())

    def refuse(source: Path, copy: Path) -> None:
        raise PermissionError(errno.EACCES, "Permission denied", str(copy))

    monkeypatch.setattr(os, "link", refuse)
    monkeypatch.setattr(shutil, "copyfile", refuse)

    assert run_backup(monkeypatch, app_settings, db_engine) == 1

    assert capsys.readouterr().err == "A file failed, so the backup stopped: Permission denied\n"
    assert not (app_settings.data_dir / "backup").exists()
    assert not (app_settings.data_dir / "backup.tmp").exists()
