"""The sweep of the photo directory, once at each start, before the app serves.

It deletes what no row names: the photos that a deletion after its commit failed to delete, the
new photo of a replacement whose commit failed, the folders of the deleted accounts, and the
temporary files of a write that stopped halfway (app/catalog/photos.py). No request writes a
photo while it runs.
"""

import json
import logging
import shutil
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

from anyio import to_thread
from sqlalchemy import select

from app.catalog.photos import TEMPORARY_SUFFIX
from app.db import SessionFactory
from app.models import Account, Item

logger = logging.getLogger(__name__)


@dataclass
class Swept:
    """What a sweep deleted, and the types of the errors that it met."""

    photos: int = 0
    folders: int = 0
    temporary: int = 0
    errors: list[str] = field(default_factory=list)


async def sweep_photos(open_session: SessionFactory, photo_dir: Path) -> None:
    """Delete under `photo_dir` the files that neither an `items.photo_file` nor an
    `items.original_photo_file` of their account names, the folders of the accounts that no longer
    exist, and the temporary files. An empty or missing directory is no error, and costs no
    query.

    It never raises, so a failure does not stop the start. The log gives the counts, and an
    error by its type alone, because a message can hold a path, and a path an account ID."""
    swept = Swept()
    try:
        folders = await to_thread.run_sync(account_folders, photo_dir)
        if folders:
            async with open_session() as session:
                rows = await session.execute(
                    select(Account.id, Item.photo_file, Item.original_photo_file)
                    .select_from(Account)
                    .outerjoin(Item, Item.account_id == Account.id)
                )
                named: dict[uuid.UUID, set[str]] = {}
                for account_id, *photo_files in rows:
                    names = named.setdefault(account_id, set())
                    names.update(name for name in photo_files if name is not None)
            await to_thread.run_sync(_sweep, folders, named, swept)
    except Exception as error:
        swept.errors.append(type(error).__name__)
    _log(swept)


def account_folders(photo_dir: Path) -> dict[uuid.UUID, Path]:
    """The folders of `photo_dir` named by an account ID as the store writes it. Anything else
    there is left as it is."""
    if not photo_dir.is_dir():
        return {}
    folders: dict[uuid.UUID, Path] = {}
    for path in photo_dir.iterdir():
        try:
            account_id = uuid.UUID(path.name)
        except ValueError:
            continue
        if str(account_id) == path.name and path.is_dir():
            folders[account_id] = path
    return folders


def _sweep(folders: dict[uuid.UUID, Path], named: dict[uuid.UUID, set[str]], swept: Swept) -> None:
    """Delete what no row names, each file or folder on its own, so that one failure stops no
    other deletion."""
    for account_id, folder in folders.items():
        if account_id not in named:
            if _deleted(partial(shutil.rmtree, folder), swept):
                swept.folders += 1
            continue
        try:
            files = [path for path in folder.iterdir() if path.is_file()]
        except OSError as error:
            swept.errors.append(type(error).__name__)
            continue
        for path in files:
            delete = partial(path.unlink, missing_ok=True)
            if path.name.endswith(TEMPORARY_SUFFIX):
                swept.temporary += _deleted(delete, swept)
            elif path.name not in named[account_id]:
                swept.photos += _deleted(delete, swept)


def _deleted(delete: Callable[[], object], swept: Swept) -> bool:
    try:
        delete()
    except OSError as error:
        swept.errors.append(type(error).__name__)
        return False
    return True


def _log(swept: Swept) -> None:
    counts = {"photos": swept.photos, "folders": swept.folders, "temporary": swept.temporary}
    if swept.errors:
        failures = {"failed": len(swept.errors), "errors": sorted(set(swept.errors))}
        logger.warning("photo sweep %s", json.dumps(counts | failures))
    elif any(counts.values()):
        logger.info("photo sweep %s", json.dumps(counts))
