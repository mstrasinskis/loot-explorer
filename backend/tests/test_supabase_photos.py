"""The photo routes and the account deletion on the Supabase store, against a fake of the
Storage REST API in respx: what the store sends, what it makes of the answers, and its
failures."""

import json
import logging
import re
import uuid
from collections.abc import Callable, Iterator
from functools import partial
from pathlib import Path

import httpx
import pytest
import respx
from fastapi import FastAPI
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.catalog import photos
from app.catalog.photo_deletions import delete_queued_photos
from app.catalog.photos import PhotoStoreError
from app.config import Settings
from app.main import create_app
from app.models import Account, PhotoDeletion
from tests.conftest import bearer, create_account, joined_session
from tests.items import get_item
from tests.photos import create_item, encode, get_photo, jpeg, open_photo, put_photo
from tests.vectors import KeyedAccount, keyed_account

pytestmark = pytest.mark.anyio

SUPABASE_URL = "https://example.supabase.co"
# A dummy. The tests never reach Supabase.
SECRET_KEY = "test-supabase-secret-key"
BUCKET = "loot"
OBJECTS_URL = f"{SUPABASE_URL}/storage/v1/object"
LIST_URL = f"{OBJECTS_URL}/list/{BUCKET}"
BUCKET_URL = f"{OBJECTS_URL}/{BUCKET}"
KEY_HEADERS = {"apikey": SECRET_KEY, "Authorization": f"Bearer {SECRET_KEY}"}
OBJECT_PATH = re.compile(r"[0-9a-f-]{36}/[0-9a-f]{32}\.(jpg|png|gif|webp)")


@pytest.fixture
def app_settings(make_settings: Callable[..., Settings]) -> Settings:
    """The app on the Supabase store. Its `photo_dir` must stay unused."""
    return make_settings(
        photo_store="supabase", supabase_url=SUPABASE_URL, supabase_secret_key=SECRET_KEY
    )


class FakeStorage:
    """A bucket of Supabase Storage in memory: its objects by path, each with its content type,
    and every request it got. The answers have the shape of the real ones, and the error bodies
    quote the path, as the real ones can."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}
        self.requests: list[httpx.Request] = []
        self.upload_status = 200
        self.deletes = True

    def upload(self, request: httpx.Request, path: str) -> httpx.Response:
        self.requests.append(request)
        if self.upload_status != 200:
            return httpx.Response(self.upload_status, json=error(f"Upload of {path} failed"))
        if path in self.objects:
            return httpx.Response(409, json=error(f"{path} already exists"))
        self.objects[path] = (request.content, request.headers["Content-Type"])
        return httpx.Response(200, json={"Key": f"{BUCKET}/{path}", "Id": str(uuid.uuid4())})

    def download(self, request: httpx.Request, path: str) -> httpx.Response:
        self.requests.append(request)
        if path not in self.objects:
            return httpx.Response(404, json=error(f"Object not found: {path}"))
        content, content_type = self.objects[path]
        return httpx.Response(200, content=content, headers={"Content-Type": content_type})

    def delete(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        paths = json.loads(request.content)["prefixes"]
        found = [path for path in paths if path in self.objects]
        if self.deletes:
            for path in found:
                del self.objects[path]
        # What was deleted, so nothing for a missing object
        return httpx.Response(200, json=[{"name": path} for path in found])

    def list_objects(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        body = json.loads(request.content)
        prefix = body["prefix"] + "/"
        names = sorted(
            path.removeprefix(prefix) for path in self.objects if path.startswith(prefix)
        )
        page = names[body["offset"] : body["offset"] + body["limit"]]
        return httpx.Response(200, json=[{"name": name, "id": str(uuid.uuid4())} for name in page])

    def paths(self) -> list[str]:
        return sorted(self.objects)


def error(message: str) -> dict[str, str]:
    return {"statusCode": "400", "error": "Error", "message": message}


@pytest.fixture
def storage() -> Iterator[FakeStorage]:
    """The Storage API of the bucket, mocked on the real paths. A request that nothing mocks
    still fails."""
    fake = FakeStorage()
    with respx.MockRouter(assert_all_called=False) as router:
        router.post(LIST_URL).mock(side_effect=fake.list_objects)
        router.post(url__regex=rf"^{re.escape(BUCKET_URL)}/(?P<path>.+)$").mock(
            side_effect=fake.upload
        )
        router.get(url__regex=rf"^{re.escape(BUCKET_URL)}/(?P<path>.+)$").mock(
            side_effect=fake.download
        )
        router.delete(BUCKET_URL).mock(side_effect=fake.delete)
        yield fake


def sent(storage: FakeStorage) -> list[tuple[str, str]]:
    """The method and the URL of each request, in order."""
    return [(request.method, str(request.url)) for request in storage.requests]


def key_headers(request: httpx.Request) -> dict[str, str]:
    return {name: request.headers[name] for name in KEY_HEADERS}


def opened(storage: FakeStorage, account: KeyedAccount, path: str) -> tuple[bytes, str]:
    """The object at `path`, opened with the account's key, with its content type."""
    content, content_type = storage.objects[path]
    return open_photo(account, path.split("/")[1], content), content_type


async def account_ids(db_connection: AsyncConnection) -> set[str]:
    return {str(account_id) for account_id in await db_connection.scalars(select(Account.id))}


async def test_put_photo_uploads_the_photo_under_the_accounts_prefix(
    api: httpx.AsyncClient, storage: FakeStorage, db_connection: AsyncConnection, tmp_path: Path
) -> None:
    token = await create_account(api)
    account = await keyed_account(db_connection, token)
    item_id, created = await create_item(api, token)
    upload = jpeg(1000, 500)

    response = await put_photo(api, token, item_id, upload)

    assert response.status_code == 200
    assert response.json() == created | {"photoVersion": response.json()["photoVersion"]}
    [path] = storage.paths()
    assert OBJECT_PATH.fullmatch(path)
    assert {path.split("/")[0]} == await account_ids(db_connection)
    assert upload not in storage.objects[path][0]
    assert opened(storage, account, path) == (upload, "application/octet-stream")
    [request] = storage.requests
    assert (request.method, str(request.url)) == ("POST", f"{BUCKET_URL}/{path}")
    assert key_headers(request) == KEY_HEADERS
    assert request.headers["Content-Type"] == "application/octet-stream"
    # No file: the store never touches PHOTO_DIR.
    assert not (tmp_path / "photos").exists()


async def test_get_photo_downloads_the_object(api: httpx.AsyncClient, storage: FakeStorage) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    upload = encode(Image.new("RGBA", (40, 30)), "PNG")
    assert (await put_photo(api, token, item_id, upload)).status_code == 200
    [path] = storage.paths()
    assert path.endswith(".png")
    storage.requests.clear()

    response = await get_photo(api, token, item_id)

    assert response.status_code == 200
    assert (response.content, response.headers["Content-Type"]) == (upload, "image/png")
    [request] = storage.requests
    assert (request.method, str(request.url)) == ("GET", f"{BUCKET_URL}/{path}")
    assert key_headers(request) == KEY_HEADERS


async def test_replacing_a_photo_deletes_the_old_object_after_the_new_one_is_stored(
    api: httpx.AsyncClient, storage: FakeStorage, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    account = await keyed_account(db_connection, token)
    item_id, _ = await create_item(api, token)
    assert (await put_photo(api, token, item_id, jpeg(40, 30))).status_code == 200
    [old_path] = storage.paths()
    storage.requests.clear()
    upload = jpeg(30, 40)

    response = await put_photo(api, token, item_id, upload)

    assert response.status_code == 200
    [new_path] = storage.paths()
    assert new_path != old_path
    assert opened(storage, account, new_path) == (upload, "application/octet-stream")
    assert sent(storage) == [("POST", f"{BUCKET_URL}/{new_path}"), ("DELETE", BUCKET_URL)]
    deletion = storage.requests[1]
    assert json.loads(deletion.content) == {"prefixes": [old_path]}
    assert key_headers(deletion) == KEY_HEADERS
    assert (await get_photo(api, token, item_id)).content == upload


async def test_deleting_an_item_deletes_only_its_object(
    api: httpx.AsyncClient, storage: FakeStorage, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    account = await keyed_account(db_connection, token)
    item_id, _ = await create_item(api, token)
    other_id, _ = await create_item(api, token)
    assert (await put_photo(api, token, item_id, jpeg(40, 30))).status_code == 200
    assert (await put_photo(api, token, other_id, jpeg(30, 40))).status_code == 200

    response = await api.delete(f"/api/items/{item_id}", headers=bearer(token))

    assert response.status_code == 204
    assert [opened(storage, account, path)[0] for path in storage.paths()] == [jpeg(30, 40)]
    assert (await get_photo(api, token, item_id)).status_code == 404
    assert (await get_photo(api, token, other_id)).content == jpeg(30, 40)


async def test_deleting_an_item_whose_object_is_gone_is_no_error(
    api: httpx.AsyncClient, storage: FakeStorage
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    assert (await put_photo(api, token, item_id, jpeg(40, 30))).status_code == 200
    storage.objects.clear()

    response = await api.delete(f"/api/items/{item_id}", headers=bearer(token))

    assert response.status_code == 204
    assert (await get_item(api, token, item_id)).status_code == 404


async def test_deleting_an_account_deletes_its_objects_page_by_page_and_no_others(
    api: httpx.AsyncClient, storage: FakeStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(photos, "LIST_PAGE_SIZE", 2)
    token, other_token = await create_account(api), await create_account(api)
    for _ in range(3):
        item_id, _ = await create_item(api, token)
        assert (await put_photo(api, token, item_id, jpeg(40, 30))).status_code == 200
    mine = storage.paths()
    other_item, _ = await create_item(api, other_token)
    assert (await put_photo(api, other_token, other_item, jpeg(30, 40))).status_code == 200
    [other_path] = [path for path in storage.paths() if path not in mine]
    [account_id] = {path.split("/")[0] for path in mine}
    storage.requests.clear()

    response = await api.delete("/api/accounts/me", headers=bearer(token))

    assert response.status_code == 204
    assert storage.paths() == [other_path]
    listing = {
        "prefix": account_id,
        "limit": 2,
        "offset": 0,
        "sortBy": {"column": "name", "order": "asc"},
    }
    assert [
        (*call, json.loads(request.content))
        for call, request in zip(sent(storage), storage.requests, strict=True)
    ] == [
        ("POST", LIST_URL, listing),
        ("DELETE", BUCKET_URL, {"prefixes": mine[:2]}),
        ("POST", LIST_URL, listing),
        ("DELETE", BUCKET_URL, {"prefixes": mine[2:]}),
        ("POST", LIST_URL, listing),
    ]
    assert all(key_headers(request) == KEY_HEADERS for request in storage.requests)
    assert (await api.get("/api/accounts/me", headers=bearer(token))).status_code == 401
    other = await api.get("/api/accounts/me", headers=bearer(other_token))
    assert other.json()["itemCount"] == 1


async def test_deleting_an_account_without_photos_lists_once_and_deletes_nothing(
    api: httpx.AsyncClient, storage: FakeStorage
) -> None:
    token = await create_account(api)

    response = await api.delete("/api/accounts/me", headers=bearer(token))

    assert response.status_code == 204
    assert sent(storage) == [("POST", LIST_URL)]


async def test_a_failed_upload_keeps_the_item_as_it_was_and_names_no_path(
    api: httpx.AsyncClient, storage: FakeStorage
) -> None:
    token = await create_account(api)
    item_id, created = await create_item(api, token)
    storage.upload_status = 500

    with pytest.raises(PhotoStoreError) as raised:
        await put_photo(api, token, item_id, jpeg(40, 30))

    # Neither the path, which holds the account ID, nor the body, which quotes it
    assert str(raised.value) == "Supabase Storage answered 500 to the upload of a photo."
    assert storage.objects == {}
    assert (await get_item(api, token, item_id)).json() == created


async def test_a_failed_commit_deletes_the_new_object(
    api: httpx.AsyncClient, storage: FakeStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    upload = jpeg(40, 30)
    saved = (await put_photo(api, token, item_id, upload)).json()
    [old_path] = storage.paths()

    async def fail(self: AsyncSession) -> None:
        raise RuntimeError("The commit failed")

    monkeypatch.setattr(AsyncSession, "commit", fail)
    with pytest.raises(RuntimeError, match="The commit failed"):
        await put_photo(api, token, item_id, jpeg(30, 40))
    monkeypatch.undo()

    assert storage.paths() == [old_path]
    assert (await get_item(api, token, item_id)).json() == saved
    assert (await get_photo(api, token, item_id)).content == upload


async def test_a_missing_object_fails_without_the_path_in_the_error(
    api: httpx.AsyncClient, storage: FakeStorage
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    assert (await put_photo(api, token, item_id, jpeg(40, 30))).status_code == 200
    storage.objects.clear()

    with pytest.raises(PhotoStoreError) as raised:
        await get_photo(api, token, item_id)

    assert str(raised.value) == "Supabase Storage answered 404 to the download of a photo."


async def test_an_account_deletion_that_deletes_nothing_fails_instead_of_looping(
    api: httpx.AsyncClient,
    app: FastAPI,
    db_connection: AsyncConnection,
    storage: FakeStorage,
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    assert (await put_photo(api, token, item_id, jpeg(40, 30))).status_code == 200
    storage.deletes = False
    storage.requests.clear()

    with caplog.at_level(logging.WARNING, logger="app.catalog.photo_deletions"):
        response = await api.delete("/api/accounts/me", headers=bearer(token))

    # The background task stopped after the second listing, and left the folder queued.
    assert response.status_code == 204
    assert sent(storage) == [("POST", LIST_URL), ("DELETE", BUCKET_URL), ("POST", LIST_URL)]
    assert '"errors": ["PhotoStoreError"]' in caplog.text
    assert (await api.get("/api/accounts/me", headers=bearer(token))).status_code == 401
    assert len(storage.paths()) == 1
    assert len((await db_connection.scalars(select(PhotoDeletion))).all()) == 1

    # The periodic job's next run, once Storage deletes again
    storage.deletes = True
    await delete_queued_photos(partial(joined_session, db_connection), app.state.photos)

    assert storage.paths() == []
    assert (await db_connection.scalars(select(PhotoDeletion))).all() == []


@pytest.mark.parametrize("missing", ["supabase_url", "supabase_secret_key"])
async def test_the_app_refuses_to_start_without_the_supabase_url_or_key(
    make_settings: Callable[..., Settings], missing: str
) -> None:
    values = {"supabase_url": SUPABASE_URL, "supabase_secret_key": SECRET_KEY, missing: None}
    app = create_app(make_settings(photo_store="supabase", **values))

    with pytest.raises(RuntimeError, match="needs SUPABASE_URL and SUPABASE_SECRET_KEY"):
        async with app.router.lifespan_context(app):
            pass
