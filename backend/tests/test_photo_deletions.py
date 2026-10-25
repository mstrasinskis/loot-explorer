"""The queue of the photos to delete: what the deletion of an item and the replacement of a photo
leave queued while the store fails, the runs that empty the queue, and their logs. The account's
deletion has its tests in tests/test_accounts.py and tests/test_supabase_photos.py."""

import errno
import logging
import os
import uuid
from functools import partial
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.accounts.tokens import hash_token
from app.catalog.photo_deletions import delete_queued_photos, queue_photo_deletion
from app.catalog.photos import DirectoryPhotoStore, get_photo_store
from app.crypto import Key
from app.models import Account, PhotoDeletion
from tests.conftest import bearer, create_account, joined_session
from tests.photos import create_item, get_photo, jpeg, open_photo_file, put_photo
from tests.vectors import keyed_account

pytestmark = pytest.mark.anyio


class FailingDeletions(DirectoryPhotoStore):
    """The directory store, whose deletions fail while `failing` is set, as a store that is down."""

    def __init__(self, photo_dir: Path) -> None:
        super().__init__(photo_dir)
        self.failing = True

    async def delete(self, account_id: uuid.UUID, name: str) -> None:
        self._fail()
        await super().delete(account_id, name)

    async def delete_account(self, account_id: uuid.UUID) -> None:
        self._fail()
        await super().delete_account(account_id)

    def _fail(self) -> None:
        if self.failing:
            raise OSError(errno.EACCES, os.strerror(errno.EACCES))


@pytest.fixture
def store(app: FastAPI, tmp_path: Path) -> FailingDeletions:
    """The store of the app's routes, in the test's PHOTO_DIR, failing its deletions at first."""
    failing = FailingDeletions(tmp_path / "photos")
    app.dependency_overrides[get_photo_store] = lambda: failing
    return failing


async def account_id_of(db_connection: AsyncConnection, token: str) -> uuid.UUID | None:
    return await db_connection.scalar(
        select(Account.id).where(Account.token_hash == hash_token(token))
    )


def photo_files(tmp_path: Path) -> list[Path]:
    return sorted(path for path in (tmp_path / "photos").rglob("*") if path.is_file())


async def queued(db_connection: AsyncConnection) -> list[tuple[uuid.UUID, str | None]]:
    rows = await db_connection.execute(
        select(PhotoDeletion.account_id, PhotoDeletion.photo_file).order_by(PhotoDeletion.id)
    )
    return [(account_id, photo_file) for account_id, photo_file in rows]


async def test_a_deleted_items_photo_stays_queued_while_the_store_fails(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    store: FailingDeletions,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    account_id = await account_id_of(db_connection, token)
    item_id, _ = await create_item(api, token)
    assert (await put_photo(api, token, item_id, jpeg(40, 30))).status_code == 200
    [file] = photo_files(tmp_path)

    with caplog.at_level(logging.WARNING, logger="app.catalog.photo_deletions"):
        response = await api.delete(f"/api/items/{item_id}", headers=bearer(token))

    # The item is gone though its photo is still in the store, queued.
    assert response.status_code == 204
    assert (await get_photo(api, token, item_id)).status_code == 404
    assert photo_files(tmp_path) == [file]
    assert await queued(db_connection) == [(account_id, file.name)]
    assert '"errors": ["PermissionError"]' in caplog.text

    store.failing = False
    await delete_queued_photos(partial(joined_session, db_connection), store)

    assert photo_files(tmp_path) == []
    assert await queued(db_connection) == []


async def test_a_replaced_photo_stays_queued_while_the_store_fails(
    api: httpx.AsyncClient, db_connection: AsyncConnection, store: FailingDeletions, tmp_path: Path
) -> None:
    token = await create_account(api)
    account = await keyed_account(db_connection, token)
    item_id, _ = await create_item(api, token)
    assert (await put_photo(api, token, item_id, jpeg(40, 30))).status_code == 200
    [old_file] = photo_files(tmp_path)
    new_photo = jpeg(60, 20)

    assert (await put_photo(api, token, item_id, new_photo)).status_code == 200

    assert (await get_photo(api, token, item_id)).content == new_photo
    assert old_file in photo_files(tmp_path)
    assert await queued(db_connection) == [(account.id, old_file.name)]

    store.failing = False
    await delete_queued_photos(partial(joined_session, db_connection), store)

    assert [open_photo_file(account, file) for file in photo_files(tmp_path)] == [new_photo]
    assert await queued(db_connection) == []


async def test_a_run_for_an_account_leaves_the_other_accounts_photos_queued(
    db_connection: AsyncConnection, tmp_path: Path
) -> None:
    store = DirectoryPhotoStore(tmp_path / "photos")
    account_id, other_id = uuid.uuid4(), uuid.uuid4()
    key = Key(os.urandom(32))
    photo_file = await store.write(key, account_id, jpeg(4, 4), "image/jpeg")
    other_file = await store.write(key, other_id, jpeg(4, 4), "image/jpeg")
    async with joined_session(db_connection) as session:
        queue_photo_deletion(session, account_id, photo_file)
        queue_photo_deletion(session, other_id, None)
        await session.commit()
    open_session = partial(joined_session, db_connection)

    await delete_queued_photos(open_session, store, account_id)

    assert [file.name for file in photo_files(tmp_path)] == [other_file]
    assert await queued(db_connection) == [(other_id, None)]

    # The periodic job's run, over every account
    await delete_queued_photos(open_session, store)

    assert photo_files(tmp_path) == []
    assert await queued(db_connection) == []


async def test_a_failed_read_of_the_queue_is_logged_by_its_type_and_never_raised(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    def open_session() -> AsyncSession:
        raise RuntimeError(f"cannot connect for {uuid.uuid4()}")

    with caplog.at_level(logging.WARNING, logger="app.catalog.photo_deletions"):
        await delete_queued_photos(open_session, DirectoryPhotoStore(tmp_path / "photos"))

    assert [record.getMessage() for record in caplog.records] == [
        'photo deletions {"failed": 1, "errors": ["RuntimeError"]}'
    ]
