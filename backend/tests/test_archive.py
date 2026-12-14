"""The archive of a catalog (app/archive/): the export, the import into another catalog, the round
trip between them, every refusal of an archive, and what a failure halfway leaves."""

import io
import json
import logging
import random
import struct
import uuid
import zipfile
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.archive import imports, reading
from app.catalog.fields import MAX_NAME_LENGTH
from app.catalog.photos import PhotoStore, get_photo_store
from app.config import Settings
from app.models import Item, Passkey
from tests.conftest import bearer, create_account
from tests.helpers import EMBEDDING_MODEL, EMBEDDING_USAGE, embed_each_text, load_by_url
from tests.items import ITEM, function, list_items, new_id, note, put_item
from tests.photos import MARKER, encode, get_photo, get_thumbnail, jpeg, put_photo, with_metadata
from tests.test_items import now_ms
from tests.test_photos import FAILED_DELETION, deletion_logs, fail_to_unlink, photo_files
from tests.vectors import account_of, stored_vectors

pytestmark = pytest.mark.anyio

EXPORT = "/api/catalog/export"
IMPORT = "/api/catalog/import"
CREATED = 1_700_000_000_000


@pytest.fixture
def settings_overrides() -> dict[str, object]:
    """The settings that a test changes, through `pytest.mark.parametrize`."""
    return {}


@pytest.fixture
def app_settings(
    make_settings: Callable[..., Settings], settings_overrides: dict[str, object]
) -> Settings:
    return make_settings(**settings_overrides)


async def export(api: httpx.AsyncClient, token: str) -> httpx.Response:
    return await api.get(EXPORT, headers=bearer(token))


async def import_archive(
    api: httpx.AsyncClient, token: str, data: bytes, *, replace: bool = False
) -> httpx.Response:
    return await api.post(
        IMPORT,
        params={"replace": "true"} if replace else None,
        content=data,
        headers={"Content-Type": "application/zip", **bearer(token)},
    )


def zip_of(files: dict[str, bytes], method: int = zipfile.ZIP_DEFLATED) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", method) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return output.getvalue()


def archive_item(item_id: str | None = None, **fields: Any) -> dict[str, Any]:
    """An item as an archive holds it."""
    return {**ITEM, "id": item_id or new_id(), "creationTime": CREATED, "photo": None, **fields}


def catalog(*items: dict[str, Any], person_notes: list[dict[str, Any]] | None = None) -> dict:
    return {"version": 3, "items": list(items), "profile": {"notes": person_notes or []}}


def archive_of(
    document: dict[str, Any], photos: dict[str, bytes] | None = None, folder: str = ""
) -> bytes:
    files = {"catalog.json": json.dumps(document).encode(), **(photos or {})}
    return zip_of({folder + name: data for name, data in files.items()})


def error_of(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def problems_of(response: httpx.Response) -> list[tuple[str, str]]:
    assert error_of(response) == (400, "invalid_catalog")
    return [(problem["field"], problem["code"]) for problem in response.json()["error"]["details"]]


async def read_profile(api: httpx.AsyncClient, token: str) -> list[dict[str, Any]]:
    response = await api.get("/api/profile", headers=bearer(token))
    assert response.status_code == 200
    return response.json()["notes"]


async def put_profile(api: httpx.AsyncClient, token: str, notes: list[dict[str, Any]]) -> None:
    response = await api.put("/api/profile", json={"notes": notes}, headers=bearer(token))
    assert response.status_code == 200, response.text


async def build_catalog(api: httpx.AsyncClient, token: str) -> dict[str, str]:
    """A catalog with a container, a lamp with a photo and a tote in the container with notes,
    one of them on the lamp, and functions, and notes about the person, one of them on the lamp.
    Returns the items' IDs by their names."""
    ids = {"Storage box": new_id(), "Desk lamp": new_id(), "Canvas tote": new_id()}
    items = {
        "Storage box": {**ITEM, "name": "Storage box", "notes": [], "isContainer": True},
        "Desk lamp": {
            **ITEM,
            "name": "Desk lamp",
            "notes": [],
            "colors": ["black", "white"],
            "purchaseDate": 1_690_000_000_000,
            "purchasePrice": 40,
            "annualUpkeep": 3,
            "daysBetweenUses": 1,
            "mark": "loved",
        },
        "Canvas tote": {
            **ITEM,
            "name": "Canvas tote",
            "storedIn": ids["Storage box"],
            "notes": [
                note("Natural canvas with long handles"),
                note("Bought with the lamp", "user", ids["Desk lamp"]),
            ],
            "functions": [function("carries groceries"), function("holds a laptop", "user")],
        },
    }
    for name, item in items.items():
        response = await put_item(api, token, ids[name], item)
        assert response.status_code == 201, response.text
    assert (await put_photo(api, token, ids["Desk lamp"], LAMP_PHOTO)).status_code == 200
    await put_profile(
        api,
        token,
        [note("I work from home", "user"), note("I read at night", "user", ids["Desk lamp"])],
    )
    return ids


LAMP_PHOTO = jpeg(64, 48)


def comparable(item: dict[str, Any], names: dict[str, str]) -> dict[str, Any]:
    """An item as a person compares it, its links by the names of their items, without what an
    import makes anew: the ID, the edit time, the versions of the photo and of its original and
    the notes' and functions' times."""
    made_anew = {
        "id",
        "lastEditedTime",
        "photoVersion",
        "originalPhotoVersion",
        "notes",
        "functions",
    }
    return {
        **{key: value for key, value in item.items() if key not in made_anew},
        "storedIn": names.get(item["storedIn"], item["storedIn"]),
        "notes": [
            (entry["text"], entry["source"], names.get(entry["relatedItemId"]))
            for entry in item["notes"]
        ],
        "functions": [(entry["text"], entry["source"]) for entry in item["functions"]],
        "hasPhoto": item["photoVersion"] is not None,
        "hasOriginal": item["originalPhotoVersion"] is not None,
    }


async def comparable_catalog(
    api: httpx.AsyncClient, token: str
) -> tuple[dict[str, dict[str, Any]], list[tuple[str, str, str | None]]]:
    items = await list_items(api, token)
    names = {item["id"]: item["name"] for item in items}
    person = [
        (entry["text"], entry["source"], names.get(entry["relatedItemId"]))
        for entry in await read_profile(api, token)
    ]
    return {item["name"]: comparable(item, names) for item in items}, person


async def ids_by_name(api: httpx.AsyncClient, token: str) -> dict[str, str]:
    return {item["name"]: item["id"] for item in await list_items(api, token)}


async def numbers(db: AsyncConnection, token: str) -> dict[str, int]:
    """The items' numbers by their IDs."""
    account = await account_of(db, token)
    rows = await db.execute(
        select(Item.id, Item.number).where(Item.account_id == account.id).order_by(Item.number)
    )
    return {str(row.id): row.number for row in rows}


# The export


async def test_the_export_is_a_zip_of_the_document_and_the_photos_that_no_cache_keeps(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    ids = await build_catalog(api, token)

    response = await export(api, token)

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["cache-control"] == "private, no-store"
    today = datetime.now(UTC).date().isoformat()
    assert response.headers["content-disposition"] == (
        f'attachment; filename="loot-explorer-catalog-{today}.zip"'
    )
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.testzip() is None
        assert archive.namelist() == [f"photos/{ids['Desk lamp']}.jpg", "catalog.json"]
        assert archive.read(f"photos/{ids['Desk lamp']}.jpg") == LAMP_PHOTO
        document = json.loads(archive.read("catalog.json"))
    assert document["version"] == 3
    # In the order of the items' numbers
    assert [item["name"] for item in document["items"]] == list(ids)
    box, lamp, tote = document["items"]
    assert [box["id"], lamp["id"], tote["id"]] == list(ids.values())
    assert (box["photo"], lamp["photo"], tote["photo"]) == (
        None,
        f"photos/{ids['Desk lamp']}.jpg",
        None,
    )
    assert tote["storedIn"] == ids["Storage box"]
    assert tote["functions"] == [function("carries groceries"), function("holds a laptop", "user")]
    assert tote["notes"] == [
        note("Natural canvas with long handles"),
        note("Bought with the lamp", "user", ids["Desk lamp"]),
    ]
    assert document["profile"] == {
        "notes": [
            note("I work from home", "user"),
            note("I read at night", "user", ids["Desk lamp"]),
        ]
    }


async def test_a_download_link_fetches_the_export_with_the_cookie_alone(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    await build_catalog(api, token)
    by_bearer = await export(api, token)

    response = await load_by_url(api, EXPORT, token)

    assert response.status_code == 200
    for name in ("content-type", "cache-control", "content-disposition"):
        assert response.headers[name] == by_bearer.headers[name], name
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.read("catalog.json") == zipfile.ZipFile(io.BytesIO(by_bearer.content)).read(
            "catalog.json"
        )


async def test_the_export_holds_no_passkey_no_sign_in_and_no_vector(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api, "Ana Lee")
    await build_catalog(api, token)
    account = await account_of(db_connection, token)
    [(credential_id, public_key)] = (
        await db_connection.execute(
            select(Passkey.credential_id, Passkey.public_key).where(
                Passkey.account_id == account.id
            )
        )
    ).all()

    response = await export(api, token)

    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        contents = response.content + b"".join(archive.read(name) for name in archive.namelist())
        document = json.loads(archive.read("catalog.json"))
    secrets = [
        credential_id,
        public_key,
        token.encode(),
        b"Ana Lee",
        str(account.id).encode(),
        account.id.hex.encode(),
    ]
    for secret in secrets:
        assert secret not in contents
    assert set(document) == {"version", "items", "profile"}
    assert set(document["profile"]) == {"notes"}
    for item in document["items"]:
        assert set(item) == {*ITEM, "id", "creationTime", "photo", "originalPhoto"}
        for entry in item["functions"]:
            assert set(entry) == {"text", "source"}


async def test_an_empty_catalog_exports_an_empty_document(api: httpx.AsyncClient) -> None:
    token = await create_account(api)

    response = await export(api, token)

    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.namelist() == ["catalog.json"]
        assert json.loads(archive.read("catalog.json")) == catalog()


async def test_the_export_leaves_out_a_photo_that_the_store_lost_and_a_container_of_no_item(
    api: httpx.AsyncClient, tmp_path: Path
) -> None:
    token = await create_account(api)
    ids = await build_catalog(api, token)
    [file] = photo_files(tmp_path)
    file.unlink()
    elsewhere = new_id()
    lamp = {**ITEM, "name": "Desk lamp", "notes": [], "storedIn": elsewhere}
    assert (await put_item(api, token, ids["Desk lamp"], lamp)).status_code == 200

    response = await export(api, token)

    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.namelist() == ["catalog.json"]
        document = json.loads(archive.read("catalog.json"))
    [lamp] = [item for item in document["items"] if item["name"] == "Desk lamp"]
    assert (lamp["photo"], lamp["storedIn"]) == (None, "")


# The import


async def test_an_exported_catalog_imports_into_another_as_the_person_saw_it(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    source = await create_account(api)
    await build_catalog(api, source)
    archive = (await export(api, source)).content
    target = await create_account(api)

    response = await import_archive(api, target, archive)

    assert response.status_code == 200, response.text
    assert response.json() == {"items": 3, "personNotes": 2, "embedded": True, "usage": None}
    assert await comparable_catalog(api, target) == await comparable_catalog(api, source)
    ids = await ids_by_name(api, target)
    assert set(ids.values()).isdisjoint((await ids_by_name(api, source)).values())
    lamp = ids["Desk lamp"]
    assert (await get_photo(api, target, lamp)).content == LAMP_PHOTO
    thumbnail = await get_thumbnail(api, target, lamp)
    assert (thumbnail.status_code, thumbnail.headers["content-type"]) == (200, "image/jpeg")
    # Numbered in the order of the source's numbers
    assert await numbers(db_connection, target) == {
        ids["Storage box"]: 1,
        ids["Desk lamp"]: 2,
        ids["Canvas tote"]: 3,
    }
    account = await account_of(db_connection, target)
    vectors = await stored_vectors(db_connection, account)
    assert all(stored.vectors.embedding is not None for stored in vectors.values())
    tote = vectors[uuid.UUID(ids["Canvas tote"])].vectors
    assert set(tote.functions) == {"carries groceries", "holds a laptop"}


async def test_an_archive_imported_twice_adds_its_items_twice_and_its_person_notes_once(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    tote = archive_item(functions=[function("carries groceries")])
    archive = archive_of(catalog(tote, person_notes=[note("I cycle to work", "user")]))

    first = await import_archive(api, token, archive)
    second = await import_archive(api, token, archive)

    assert first.json()["items"] == second.json()["items"] == 1
    assert (first.json()["personNotes"], second.json()["personNotes"]) == (1, 0)
    items = await list_items(api, token)
    assert [item["name"] for item in items] == [ITEM["name"], ITEM["name"]]
    assert sorted((await numbers(db_connection, token)).values()) == [1, 2]
    assert [entry["text"] for entry in await read_profile(api, token)] == ["I cycle to work"]


async def test_a_replacing_import_restores_the_catalog_in_place_of_its_items(
    api: httpx.AsyncClient, db_connection: AsyncConnection, tmp_path: Path
) -> None:
    token = await create_account(api)
    old_ids = await build_catalog(api, token)
    exported = await comparable_catalog(api, token)
    archive = (await export(api, token)).content
    # What the catalog gained since the export, which the restore takes away
    umbrella = new_id()
    assert (await put_item(api, token, umbrella, {**ITEM, "name": "Umbrella"})).status_code == 201
    assert (await put_photo(api, token, umbrella, jpeg(20, 20))).status_code == 200
    await put_profile(api, token, [note("I moved house", "user")])
    other = await create_account(api)
    await build_catalog(api, other)
    others = await comparable_catalog(api, other)
    files = set(photo_files(tmp_path))

    response = await import_archive(api, token, archive, replace=True)

    assert response.status_code == 200, response.text
    assert response.json() == {"items": 3, "personNotes": 2, "embedded": True, "usage": None}
    assert await comparable_catalog(api, token) == exported
    ids = await ids_by_name(api, token)
    assert set(ids.values()).isdisjoint([*old_ids.values(), umbrella])
    # Numbered after the deleted items, as after a deletion
    assert sorted((await numbers(db_connection, token)).values()) == [5, 6, 7]
    assert (await get_photo(api, token, ids["Desk lamp"])).content == LAMP_PHOTO
    # The old photos left the store after the commit, and the other catalog's stayed: the files
    # are the other's lamp and the new lamp.
    after = set(photo_files(tmp_path))
    assert (len(files), len(after), len(after & files)) == (3, 2, 1)
    assert await comparable_catalog(api, other) == others


async def test_a_replacing_import_whose_old_photos_cannot_be_deleted_still_restores(
    api: httpx.AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    await build_catalog(api, token)
    exported = await comparable_catalog(api, token)
    archive = (await export(api, token)).content
    [old_file] = photo_files(tmp_path)

    monkeypatch.setattr(Path, "unlink", fail_to_unlink)
    response = await import_archive(api, token, archive, replace=True)
    monkeypatch.undo()

    # The restore stands, and the old lamp's file waits for the sweep at the next start.
    assert response.status_code == 200, response.text
    assert await comparable_catalog(api, token) == exported
    assert old_file in photo_files(tmp_path)
    assert len(photo_files(tmp_path)) == 2
    assert deletion_logs(caplog) == [FAILED_DELETION]


async def test_an_archive_restored_twice_leaves_one_copy_and_an_empty_one_empties_the_catalog(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    tote = archive_item(functions=[function("carries groceries")])
    archive = archive_of(catalog(tote, person_notes=[note("I cycle to work", "user")]))

    first = await import_archive(api, token, archive, replace=True)
    second = await import_archive(api, token, archive, replace=True)

    assert (first.json()["items"], first.json()["personNotes"]) == (1, 1)
    assert (second.json()["items"], second.json()["personNotes"]) == (1, 1)
    assert [item["name"] for item in await list_items(api, token)] == [ITEM["name"]]
    assert [entry["text"] for entry in await read_profile(api, token)] == ["I cycle to work"]

    empty = await import_archive(api, token, archive_of(catalog()), replace=True)

    assert (empty.status_code, empty.json()["items"], empty.json()["personNotes"]) == (200, 0, 0)
    assert await list_items(api, token) == []
    assert await read_profile(api, token) == []


async def test_a_refused_replacing_import_changes_nothing(
    api: httpx.AsyncClient, tmp_path: Path
) -> None:
    token = await create_account(api)
    await build_catalog(api, token)
    before = await comparable_catalog(api, token)
    items = [archive_item(photo="photos/a.jpg"), archive_item(photo="photos/b.jpg")]
    photos = {"photos/a.jpg": jpeg(30, 20), "photos/b.jpg": b"%PDF-1.7 not an image"}
    files = photo_files(tmp_path)

    response = await import_archive(api, token, archive_of(catalog(*items), photos), replace=True)

    assert problems_of(response) == [("items.1.photo", "unsupported_image")]
    assert await comparable_catalog(api, token) == before
    assert photo_files(tmp_path) == files


async def test_the_imported_items_follow_the_catalogs_own(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    own = new_id()
    assert (await put_item(api, token, own, ITEM)).status_code == 201
    await put_profile(api, token, [note("I swim on Mondays", "user")])
    person_notes = [note("I swim on Mondays", "user"), note("I cycle to work", "user")]
    imported = archive_item(name="Desk lamp")

    response = await import_archive(
        api, token, archive_of(catalog(imported, person_notes=person_notes))
    )

    assert response.json()["personNotes"] == 1
    ids = await ids_by_name(api, token)
    assert await numbers(db_connection, token) == {own: 1, ids["Desk lamp"]: 2}
    notes = await read_profile(api, token)
    assert [entry["text"] for entry in notes] == ["I swim on Mondays", "I cycle to work"]


async def test_the_import_keeps_the_creation_time_but_never_one_after_it(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    past = archive_item(name="Old lamp", creationTime=CREATED)
    future = archive_item(name="New lamp", creationTime=now_ms() + 10**9)

    before = now_ms()
    await import_archive(api, token, archive_of(catalog(past, future)))
    after = now_ms()

    items = {item["name"]: item for item in await list_items(api, token)}
    assert items["Old lamp"]["creationTime"] == CREATED
    assert before <= items["New lamp"]["creationTime"] <= after
    assert all(before <= item["lastEditedTime"] <= after for item in items.values())


async def test_an_unknown_purchase_date_of_an_older_release_imports_as_the_day_it_was_added(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    unknown = archive_item(name="Old lamp", purchaseDate=-1, creationTime=CREATED)
    dated = archive_item(name="Desk lamp", purchaseDate=1_690_000_000_000)

    await import_archive(api, token, archive_of(catalog(unknown, dated)))

    items = {item["name"]: item for item in await list_items(api, token)}
    assert items["Old lamp"]["purchaseDate"] == CREATED
    assert items["Desk lamp"]["purchaseDate"] == 1_690_000_000_000


async def test_the_import_keeps_the_quantity_and_reads_a_document_of_version_1_as_one_each(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    glasses = archive_item(name="Wine glass", quantity=6)
    older = catalog(archive_item(name="Desk lamp"))
    older["version"] = 1
    del older["items"][0]["quantity"]

    await import_archive(api, token, archive_of(catalog(glasses)))
    response = await import_archive(api, token, archive_of(older))

    assert response.status_code == 200
    items = {item["name"]: item for item in await list_items(api, token)}
    assert (items["Wine glass"]["quantity"], items["Desk lamp"]["quantity"]) == (6, 1)


async def test_a_blurred_photo_goes_with_its_original_and_comes_back_blurred(
    api: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    source = await create_account(api)
    item_id = new_id()
    await put_item(api, source, item_id, ITEM | {"name": "Desk lamp"})
    blurred, original = jpeg(64, 48), jpeg(48, 64)
    await put_photo(api, source, item_id, blurred, original=original)
    photo, kept = f"photos/{item_id}.jpg", f"photos/{item_id}-original.jpg"

    with caplog.at_level(logging.INFO, logger="app.main"):
        archive = (await export(api, source)).content

    with zipfile.ZipFile(io.BytesIO(archive)) as opened:
        assert opened.namelist() == [photo, kept, "catalog.json"]
        assert (opened.read(photo), opened.read(kept)) == (blurred, original)
        [item] = json.loads(opened.read("catalog.json"))["items"]
    assert (item["photo"], item["originalPhoto"]) == (photo, kept)
    assert '"export_photos": 1, "export_originals": 1' in caplog.text
    target = await create_account(api)

    response = await import_archive(api, target, archive)

    assert response.status_code == 200, response.text
    [imported] = await list_items(api, target)
    assert imported["originalPhotoVersion"] not in (None, imported["photoVersion"])
    assert (await get_photo(api, target, imported["id"])).content == blurred
    url = f"/api/items/{imported['id']}/original-photo"
    assert (await api.get(url, headers=bearer(target))).content == original
    assert '"import_photos": 1, "import_originals": 1' in caplog.text


async def test_a_document_of_version_2_imports_its_photos_without_originals(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    # An item of version 2 has no originalPhoto.
    older = catalog(archive_item(photo="photos/a.jpg"))
    older["version"] = 2

    response = await import_archive(api, token, archive_of(older, {"photos/a.jpg": jpeg(30, 20)}))

    assert response.status_code == 200, response.text
    [imported] = await list_items(api, token)
    assert imported["photoVersion"] is not None
    assert imported["originalPhotoVersion"] is None


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"originalPhoto": "photos/a-original.jpg"}, "original_without_photo"),
        ({"photo": "photos/a.jpg", "originalPhoto": "photos/none.jpg"}, "missing_photo"),
        ({"photo": "photos/a.jpg", "originalPhoto": "photos/a.jpg"}, "duplicate_photo"),
    ],
    ids=["without its photo", "without its entry", "the photo's own entry"],
)
async def test_an_original_without_its_photo_or_an_entry_of_its_own_is_refused(
    api: httpx.AsyncClient, tmp_path: Path, fields: dict[str, str], code: str
) -> None:
    token = await create_account(api)
    photos = {"photos/a.jpg": jpeg(30, 20), "photos/a-original.jpg": jpeg(20, 30)}

    response = await import_archive(api, token, archive_of(catalog(archive_item(**fields)), photos))

    assert problems_of(response) == [("items.0.originalPhoto", code)]
    assert photo_files(tmp_path) == []


async def test_an_original_that_is_another_items_photo_is_refused(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    items = [
        archive_item(photo="photos/a.jpg"),
        archive_item(photo="photos/b.jpg", originalPhoto="photos/a.jpg"),
    ]
    photos = {"photos/a.jpg": jpeg(30, 20), "photos/b.jpg": jpeg(20, 30)}

    response = await import_archive(api, token, archive_of(catalog(*items), photos))

    assert problems_of(response) == [("items.1.originalPhoto", "duplicate_photo")]


async def test_an_original_that_is_no_image_is_refused_and_its_photo_deleted(
    api: httpx.AsyncClient, tmp_path: Path
) -> None:
    token = await create_account(api)
    item = archive_item(photo="photos/a.jpg", originalPhoto="photos/a-original.jpg")
    photos = {"photos/a.jpg": jpeg(30, 20), "photos/a-original.jpg": b"%PDF-1.7 not an image"}

    response = await import_archive(api, token, archive_of(catalog(item), photos))

    assert problems_of(response) == [("items.0.originalPhoto", "unsupported_image")]
    assert await list_items(api, token) == []
    assert photo_files(tmp_path) == []


async def test_a_replacing_import_deletes_the_originals_of_the_items_it_replaces(
    api: httpx.AsyncClient, tmp_path: Path
) -> None:
    token = await create_account(api)
    item_id = new_id()
    await put_item(api, token, item_id, ITEM)
    await put_photo(api, token, item_id, jpeg(40, 30), original=jpeg(30, 40))
    assert len(photo_files(tmp_path)) == 2

    response = await import_archive(api, token, archive_of(catalog(archive_item())), replace=True)

    assert response.status_code == 200, response.text
    assert photo_files(tmp_path) == []


async def test_an_archive_packed_again_in_a_folder_imports(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    item = archive_item(photo="photos/lamp.png")
    photo = encode(Image.new("RGB", (30, 20), "teal"), "PNG")
    packed = io.BytesIO(archive_of(catalog(item), {"photos/lamp.png": photo}, folder="Catalog/"))
    # What macOS adds when it packs a folder
    with zipfile.ZipFile(packed, "a") as archive:
        archive.writestr("__MACOSX/Catalog/._catalog.json", b"\x00\x05\x16\x07")

    response = await import_archive(api, token, packed.getvalue())

    assert response.status_code == 200, response.text
    [saved] = await list_items(api, token)
    assert (await get_photo(api, token, saved["id"])).content == photo


async def test_an_imported_photo_is_stored_without_its_metadata(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    item = archive_item(photo="photos/lamp.jpg")
    photo = with_metadata("JPEG")

    response = await import_archive(
        api, token, archive_of(catalog(item), {"photos/lamp.jpg": photo})
    )

    assert response.status_code == 200, response.text
    [saved] = await list_items(api, token)
    stored = (await get_photo(api, token, saved["id"])).content
    assert MARKER not in stored
    assert MARKER not in (await get_thumbnail(api, token, saved["id"])).content
    assert Image.open(io.BytesIO(stored)).size == (40, 30)


async def test_an_entrys_name_is_never_a_path_on_the_server(
    api: httpx.AsyncClient, tmp_path: Path
) -> None:
    token = await create_account(api)
    climbing = archive_item(name="Climbing", photo="../../outside.jpg")
    absolute = archive_item(name="Absolute", photo=str(tmp_path / "secret.jpg"))
    (tmp_path / "secret.jpg").write_bytes(jpeg(8, 8))
    photo = jpeg(30, 20)

    refused = await import_archive(
        api, token, archive_of(catalog(climbing, absolute), {"../../outside.jpg": photo})
    )
    # A name is an entry of the archive or nothing, whatever the server's disk holds there.
    assert problems_of(refused) == [("items.1.photo", "missing_photo")]

    response = await import_archive(
        api, token, archive_of(catalog(climbing), {"../../outside.jpg": photo})
    )

    assert response.status_code == 200, response.text
    [saved] = await list_items(api, token)
    assert (await get_photo(api, token, saved["id"])).content == photo
    # Written under a name that the server made, in the account's folder, and nowhere else
    [stored] = photo_files(tmp_path)
    assert stored.name != "outside.jpg"
    assert not list(tmp_path.parent.glob("outside.jpg"))
    assert not list(tmp_path.glob("outside.jpg"))


async def test_the_import_embeds_up_to_a_hundred_texts_a_request(
    api: httpx.AsyncClient, embeddings_route: respx.Route
) -> None:
    token = await create_account(api)
    items = [archive_item(name=f"Item {index}", notes=[]) for index in range(101)]

    response = await import_archive(api, token, archive_of(catalog(*items)))

    assert response.json()["items"] == 101
    texts = [json.loads(call.request.content)["input"] for call in embeddings_route.calls]
    assert [len(batch) for batch in texts] == [100, 1]


async def test_the_import_records_and_sums_what_its_embeddings_billed(
    api: httpx.AsyncClient, embeddings_route: respx.Route
) -> None:
    token = await create_account(api)
    embeddings_route.mock(side_effect=lambda request: embed_each_text(request, EMBEDDING_USAGE))
    item = archive_item(functions=[function("carries groceries")])

    response = await import_archive(api, token, archive_of(catalog(item)))

    assert response.json()["usage"] == {
        "model": EMBEDDING_MODEL,
        "promptTokens": 24,
        "completionTokens": 0,
        "totalTokens": 24,
        "costCents": 0.000048,
    }
    usage = (await api.get("/api/usage", headers=bearer(token))).json()
    assert (usage["requestCount"], usage["totalTokens"]) == (2, 24)


async def test_a_failed_embedding_keeps_the_items_without_their_vectors(
    api: httpx.AsyncClient,
    embeddings_route: respx.Route,
    db_connection: AsyncConnection,
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    embeddings_route.mock(return_value=httpx.Response(500))
    items = [
        archive_item(name="Desk lamp"),
        archive_item(functions=[function("carries groceries")]),
    ]

    with caplog.at_level(logging.INFO, logger="app.main"):
        response = await import_archive(api, token, archive_of(catalog(*items)))

    assert response.status_code == 200
    assert response.json() == {"items": 2, "personNotes": 0, "embedded": False, "usage": None}
    assert len(await list_items(api, token)) == 2
    account = await account_of(db_connection, token)
    vectors = await stored_vectors(db_connection, account)
    assert all(stored.vectors.embedding is None for stored in vectors.values())
    assert '"embedding_error": "provider_error"' in caplog.text


async def test_the_log_holds_counts_and_no_content(
    api: httpx.AsyncClient, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    source = await create_account(api)
    await build_catalog(api, source)
    [file] = photo_files(tmp_path)
    target = await create_account(api)

    with caplog.at_level(logging.INFO, logger="app.main"):
        archive = (await export(api, source)).content
        await import_archive(api, target, archive)

    assert '"export_items": 3, "export_photos": 1' in caplog.text
    assert '"import_photos": 1, "import_originals": 0, "import_items": 3' in caplog.text
    assert "import_removed_items" not in caplog.text
    caplog.clear()

    with caplog.at_level(logging.INFO, logger="app.main"):
        await import_archive(api, target, archive, replace=True)

    assert '"import_items": 3, "import_removed_items": 3' in caplog.text
    for content in ("Canvas tote", "Natural canvas", "carries groceries", "I work from home"):
        assert content not in caplog.text
    assert file.name not in caplog.text
    assert all(path.name not in caplog.text for path in photo_files(tmp_path))


# The refusals


@pytest.mark.parametrize(
    "body",
    [b"", b"not a zip", b"PK\x03\x04" + bytes(40), b"PK\x05\x06" + bytes(10)],
    ids=["empty", "text", "an entry without a directory", "a cut directory"],
)
async def test_a_file_that_is_no_zip_is_refused(api: httpx.AsyncClient, body: bytes) -> None:
    token = await create_account(api)

    response = await import_archive(api, token, body)

    assert error_of(response) == (400, "not_an_archive")


async def test_a_photo_that_fails_its_crc_is_refused_and_leaves_no_file(
    api: httpx.AsyncClient, tmp_path: Path
) -> None:
    token = await create_account(api)
    photo = jpeg(30, 20)
    document = json.dumps(catalog(archive_item(photo="photos/a.jpg"))).encode()
    archive = bytearray(
        zip_of({"catalog.json": document, "photos/a.jpg": photo}, zipfile.ZIP_STORED)
    )
    at = archive.index(photo[100:120])
    archive[at] ^= 0xFF

    response = await import_archive(api, token, bytes(archive))

    assert error_of(response) == (400, "not_an_archive")
    assert await list_items(api, token) == []
    assert photo_files(tmp_path) == []


async def test_an_entry_packed_another_way_or_encrypted_is_refused(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    document = json.dumps(catalog()).encode()
    bzip2 = zip_of({"catalog.json": document}, zipfile.ZIP_BZIP2)
    # zipfile writes no encrypted entry: the flag of encryption is set in the central directory,
    # which the reader reads.
    encrypted = bytearray(zip_of({"catalog.json": document}))
    header = encrypted.rindex(b"PK\x01\x02")
    encrypted[header + 8] |= 0x1

    for body in (bzip2, bytes(encrypted)):
        response = await import_archive(api, token, body)

        assert error_of(response) == (400, "not_an_archive")


@pytest.mark.parametrize(
    "files",
    [
        {},
        {"photos/a.jpg": b"x"},
        {"notes/catalog.json.bak": b"{}"},
        {"one/catalog.json": b"{}", "two/catalog.json": b"{}"},
        {"one/two/catalog.json": b"{}"},
    ],
    ids=["empty", "none", "another name", "two folders", "deeper"],
)
async def test_an_archive_without_its_document_is_refused(
    api: httpx.AsyncClient, files: dict[str, bytes]
) -> None:
    token = await create_account(api)

    response = await import_archive(api, token, zip_of(files))

    assert error_of(response) == (400, "missing_catalog")


async def test_a_document_that_is_no_json_or_has_no_version_is_refused(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)

    for document in (b"{", b"[]", b'{"items": []}', b'{"version": "1"}'):
        response = await import_archive(api, token, zip_of({"catalog.json": document}))

        assert error_of(response) == (400, "invalid_catalog"), document


async def test_a_document_of_another_version_is_refused_as_such(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    # Its items would not pass this release's checks: the version is read first.
    document = {"version": 4, "things": [{"title": "Desk lamp"}]}

    response = await import_archive(api, token, archive_of(document))

    assert error_of(response) == (400, "unsupported_catalog_version")
    assert response.json()["error"]["message"] == (
        "The catalog is of version 4, and this release reads versions 1, 2 and 3."
    )


async def test_an_item_that_a_save_would_refuse_is_refused_at_its_place(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    good = archive_item()
    bad = archive_item(name="x" * (MAX_NAME_LENGTH + 1), colors=["plaid"], vectors=[0.1])
    del bad["category"]

    response = await import_archive(api, token, archive_of(catalog(good, bad)))

    assert set(problems_of(response)) >= {
        ("items.1.name", "string_too_long"),
        ("items.1.colors.0", "literal_error"),
        ("items.1.category", "missing"),
        ("items.1.vectors", "extra_forbidden"),
    }
    assert await list_items(api, token) == []


async def test_the_links_of_the_archive_are_checked(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    box = archive_item(name="Box", isContainer=True, photo="photos/box.jpg")
    unknown = new_id()
    items = [
        box,
        archive_item(box["id"]),
        archive_item(storedIn=unknown),
        archive_item(photo="photos/box.jpg"),
        archive_item(photo="photos/none.jpg"),
        archive_item(notes=[note("Next to the box", "user", unknown)]),
    ]
    items.append(archive_item(storedIn=items[-1]["id"]))
    selfish = archive_item()
    selfish["storedIn"] = selfish["id"]
    selfish["notes"] = [note("Itself", "user", selfish["id"])]
    items.append(selfish)
    person_notes = [note("Near the box", "user", unknown)]

    response = await import_archive(
        api,
        token,
        archive_of(catalog(*items, person_notes=person_notes), {"photos/box.jpg": jpeg(8, 8)}),
    )

    assert problems_of(response) == [
        ("items.1.id", "duplicate_item"),
        ("items.2.storedIn", "unknown_container"),
        ("items.3.photo", "duplicate_photo"),
        ("items.4.photo", "missing_photo"),
        ("items.5.notes.0.relatedItemId", "unknown_related_item"),
        ("items.7.storedIn", "stored_in_self"),
        ("items.7.notes.0.relatedItemId", "related_item_self"),
        ("profile.notes.0.relatedItemId", "unknown_related_item"),
    ]


async def test_a_photo_that_is_no_image_is_refused_and_the_photos_before_it_are_deleted(
    api: httpx.AsyncClient, tmp_path: Path
) -> None:
    token = await create_account(api)
    items = [archive_item(photo="photos/a.jpg"), archive_item(photo="photos/b.jpg")]
    photos = {"photos/a.jpg": jpeg(30, 20), "photos/b.jpg": b"%PDF-1.7 not an image"}

    response = await import_archive(api, token, archive_of(catalog(*items), photos))

    assert problems_of(response) == [("items.1.photo", "unsupported_image")]
    assert await list_items(api, token) == []
    assert photo_files(tmp_path) == []


@pytest.mark.parametrize("settings_overrides", [{"max_upload_bytes": 100}])
async def test_a_photo_larger_than_an_upload_is_refused_by_its_declared_size(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    photo = jpeg(30, 20)
    assert len(photo) > 100

    response = await import_archive(
        api, token, archive_of(catalog(archive_item(photo="photos/a.jpg")), {"photos/a.jpg": photo})
    )

    assert problems_of(response) == [("items.0.photo", "image_too_large")]


@pytest.mark.parametrize("settings_overrides", [{"max_upload_bytes": 300}])
async def test_an_original_larger_than_an_upload_is_refused_by_its_declared_size(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    item = archive_item(photo="photos/a.png", originalPhoto="photos/a-original.jpg")
    small = encode(Image.new("RGB", (8, 8), "teal"), "PNG")
    photos = {"photos/a.png": small, "photos/a-original.jpg": jpeg(30, 20)}
    assert len(small) <= 300 < len(photos["photos/a-original.jpg"])

    response = await import_archive(api, token, archive_of(catalog(item), photos))

    assert problems_of(response) == [("items.0.originalPhoto", "image_too_large")]


async def test_more_notes_about_the_person_than_a_profile_takes_are_refused(
    api: httpx.AsyncClient, tmp_path: Path
) -> None:
    token = await create_account(api)
    await put_profile(api, token, [note(f"Note {index}", "user") for index in range(99)])
    person_notes = [note("Note 0", "user"), note("New one", "user"), note("Another", "user")]
    item = archive_item(photo="photos/a.jpg")

    response = await import_archive(
        api,
        token,
        archive_of(catalog(item, person_notes=person_notes), {"photos/a.jpg": jpeg(8, 8)}),
    )

    assert error_of(response) == (400, "too_many_notes")
    assert await list_items(api, token) == []
    assert len(await read_profile(api, token)) == 99
    assert photo_files(tmp_path) == []


@pytest.mark.parametrize("settings_overrides", [{"max_import_bytes": 100_000}])
async def test_an_archive_that_unpacks_beyond_the_limit_is_refused(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    # 40 MiB of zeros, a few dozen kilobytes packed: beyond MAX_IMPORT_BYTES with the document's
    # 32 MiB
    bomb = zip_of({"catalog.json": json.dumps(catalog()).encode(), "zeros": bytes(40 << 20)})
    assert len(bomb) < 100_000

    response = await import_archive(api, token, bomb)

    assert error_of(response) == (413, "archive_too_large")


async def test_a_document_beyond_its_limit_is_refused(
    api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = await create_account(api)
    monkeypatch.setattr(reading, "MAX_DOCUMENT_BYTES", 10)

    response = await import_archive(api, token, archive_of(catalog()))

    assert error_of(response) == (413, "archive_too_large")


async def test_an_archive_of_too_many_entries_is_refused_before_they_are_read(
    api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = await create_account(api)
    files = {"catalog.json": json.dumps(catalog()).encode()}
    files |= {f"extra/{index}": b"" for index in range(5)}
    monkeypatch.setattr(reading, "MAX_ENTRIES", 5)

    response = await import_archive(api, token, zip_of(files))

    assert error_of(response) == (413, "archive_too_large")


async def test_a_directory_that_declares_more_entries_than_it_holds_is_refused(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    archive = bytearray(archive_of(catalog()))
    end = archive.rindex(b"PK\x05\x06")
    # The record's count of entries on this disk and in all, as a ZIP64 archive has it
    struct.pack_into("<HH", archive, end + 8, 0xFFFF, 0xFFFF)

    response = await import_archive(api, token, bytes(archive))

    assert error_of(response) == (413, "archive_too_large")


async def test_an_archive_with_a_zip64_end_record_is_refused_whatever_its_end_record_declares(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    archive = archive_of(catalog(archive_item()))
    end = archive.rindex(b"PK\x05\x06")
    entries, directory_bytes, directory_at = struct.unpack_from("<HII", archive, end + 10)
    # The ZIP64 end record and its locator, between the directory and the end record, which
    # stays as it was: zipfile reads the directory by the ZIP64 record's count and size.
    zip64_end = struct.pack(
        "<4sQ2H2L4Q", b"PK\x06\x06", 44, 45, 45, 0, 0, entries, entries, directory_bytes,
        directory_at,
    )  # fmt: skip
    locator = struct.pack("<4sLQL", b"PK\x06\x07", 0, end, 1)
    zip64 = archive[:end] + zip64_end + locator + archive[end:]
    assert zipfile.ZipFile(io.BytesIO(zip64)).namelist() == ["catalog.json"]

    response = await import_archive(api, token, zip64)

    assert error_of(response) == (413, "archive_too_large")
    assert await list_items(api, token) == []


@pytest.mark.parametrize(
    "settings_overrides", [{"max_import_bytes": 200_000, "max_upload_bytes": 1000}]
)
async def test_the_body_has_the_imports_own_limit(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    # Larger than an upload with its slack, within the import's limit: an entry that no item
    # names is ignored.
    padding = random.Random(0).randbytes(150_000)
    within = zip_of({"catalog.json": json.dumps(catalog()).encode(), "padding": padding})
    beyond = within + bytes(200_000)

    accepted = await import_archive(api, token, within)
    refused = await import_archive(api, token, beyond)

    assert accepted.status_code == 200, accepted.text
    assert error_of(refused) == (413, "request_too_large")
    other = await api.put("/api/profile", content=bytes(len(within)), headers=bearer(token))
    assert error_of(other) == (413, "request_too_large")


async def test_an_import_without_a_sign_in_is_refused_before_its_body_is_read(
    api: httpx.AsyncClient,
) -> None:
    read: list[bytes] = []

    async def body() -> AsyncIterator[bytes]:
        chunk = archive_of(catalog(archive_item()))
        read.append(chunk)
        yield chunk

    headers = {"Content-Type": "application/zip"}
    refused = await api.post(IMPORT, content=body(), headers=headers)

    assert error_of(refused) == (401, "unauthorized")
    assert read == []
    token = await create_account(api)
    accepted = await api.post(IMPORT, content=body(), headers={**headers, **bearer(token)})
    assert accepted.status_code == 200
    assert len(read) == 1


# A failure halfway


class FailingStore(PhotoStore):
    """A store whose second write fails, as a full disk would."""

    writes = 0

    async def write(self, account_id: uuid.UUID, data: bytes, mime_type: str) -> str:
        FailingStore.writes += 1
        if FailingStore.writes == 2:
            raise OSError(28, "No space left on device")
        return await super().write(account_id, data, mime_type)


async def test_a_failed_photo_write_adds_nothing_and_deletes_the_photos_written(
    app: FastAPI, api: httpx.AsyncClient, tmp_path: Path
) -> None:
    token = await create_account(api)
    FailingStore.writes = 0
    app.dependency_overrides[get_photo_store] = lambda: FailingStore(tmp_path / "data" / "photos")
    items = [archive_item(photo=f"photos/{index}.jpg") for index in range(3)]
    photos = {f"photos/{index}.jpg": jpeg(20, 10 + index) for index in range(3)}

    with pytest.raises(OSError, match="No space left"):
        await import_archive(api, token, archive_of(catalog(*items), photos))

    assert FailingStore.writes == 2
    assert await list_items(api, token) == []
    assert photo_files(tmp_path) == []


async def test_a_failed_write_of_the_rows_adds_nothing_and_deletes_the_photos(
    api: httpx.AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = await create_account(api)
    await put_profile(api, token, [note("I swim on Mondays", "user")])

    async def fail(*args: object) -> None:
        raise RuntimeError("The write failed")

    # After the items' rows, within their transaction
    monkeypatch.setattr(imports, "replace_notes", fail)
    item = archive_item(photo="photos/a.jpg")
    archive = archive_of(
        catalog(item, person_notes=[note("I cycle to work", "user")]), {"photos/a.jpg": jpeg(8, 8)}
    )

    with pytest.raises(RuntimeError, match="The write failed"):
        await import_archive(api, token, archive)
    monkeypatch.undo()

    assert await list_items(api, token) == []
    assert [entry["text"] for entry in await read_profile(api, token)] == ["I swim on Mondays"]
    assert photo_files(tmp_path) == []
