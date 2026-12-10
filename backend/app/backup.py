"""A backup of the data directory, taken while the app serves.

Run `uv run python -m app.backup`, or `docker compose exec loot-explorer python -m app.backup` in
the image. It writes a copy of the database and the photos into `backup/` of the data directory,
or into the directory that its argument names, laid out as a data directory, so that a restore
puts that folder in place of the data directory. The copy holds every catalog in the clear, as
the data directory does (ADR-0039), and the command prints where it wrote, nothing of the
content.

The copy is consistent because no photo is changed in place: it is written under a new random
name, and deleted after the commit that lets go of it (ADR-0041). So the command links the photos
into the copy while the app writes, then takes the database's write lock, links the photos
written since and begins a read on a second connection, whose snapshot of the database, in WAL
mode, stays as it was under the lock. It lets go of the lock, after milliseconds, and copies that
snapshot with SQLite's online backup while the app writes again. Every photo that the copied
database names is in the copy, since no commit happened between the links and the snapshot. A
photo that a write waiting for the lock wrote may be in the copy too, named by no row of it, and
the start's sweep deletes it after a restore.

The copy is built in `backup.tmp/`, then swapped in for `backup/` with renames, so that a backup
tool that reads `backup/` on a schedule never reads half of one. A hard link takes no space until
the app deletes its photo. Where a link fails, as on another file system, the photo is copied.
"""

import argparse
import os
import shutil
import sqlite3
import sys
from collections.abc import Generator
from contextlib import closing, contextmanager
from pathlib import Path

from app.catalog.photo_sweep import account_folders
from app.catalog.photos import TEMPORARY_SUFFIX, sync_directory
from app.commands import open_settings, report_failure
from app.config import Settings
from app.db import BUSY_TIMEOUT_SECONDS

# The folder of the data directory that the copy goes into, unless the argument names another
BACKUP_DIR = "backup"
# What Finder writes into a folder that it shows, which a copy may hold beside its own files
FINDER_FILE = ".DS_Store"


class Refused(Exception):
    """A backup that the command does not start, with the reason for whoever runs it."""


def back_up(settings: Settings, target: Path) -> None:
    """Write a consistent copy of the data directory into `target`, in place of the copy there.
    A failed run leaves the copy that was there as it was."""
    if not settings.database_file.is_file():
        raise Refused("The data directory holds no database, so there is nothing to back up.")
    built = target.with_name(f"{target.name}.tmp")
    old = target.with_name(f"{target.name}.old")
    _check_places(settings, (target, built, old))
    _clear_leftovers(target, built, old)
    try:
        _build(settings, built)
        _swap(built, target, old)
    except BaseException:
        shutil.rmtree(built, ignore_errors=True)
        raise


def _layout(settings: Settings, directory: Path) -> Settings:
    """The settings of a data directory at `directory`, which name its database and photos."""
    return settings.model_copy(update={"data_dir": directory})


def _check_places(settings: Settings, places: tuple[Path, ...]) -> None:
    """Refuse a place that is the data directory, holds it or lies among its photos, and one that
    holds anything but a copy, since the swap replaces it whole."""
    data_dir = settings.data_dir.resolve()
    photo_dir = settings.photo_dir.resolve()
    for place in places:
        resolved = place.resolve()
        if data_dir.is_relative_to(resolved) or resolved.is_relative_to(photo_dir):
            raise Refused(
                f"The copy cannot go to {place}: it would hold the data directory or lie among "
                "its photos."
            )
        if (place.exists() or place.is_symlink()) and not _is_a_copy(settings, place):
            raise Refused(
                f"{place} holds what is not a copy of the data directory, so the backup leaves "
                "it as it is. Name a new or empty directory."
            )


def _is_a_copy(settings: Settings, place: Path) -> bool:
    """Whether `place` is a directory that holds no more than a copy does."""
    if place.is_symlink() or not place.is_dir():
        return False
    database = settings.database_file.name
    allowed = {database, f"{database}-wal", f"{database}-shm", settings.photo_dir.name, FINDER_FILE}
    return all(entry.name in allowed for entry in place.iterdir())


def _clear_leftovers(target: Path, built: Path, old: Path) -> None:
    """Undo what a stopped run left: a copy half built, and the copy before it, which a swap
    stopped between its renames left aside."""
    if built.exists():
        shutil.rmtree(built)
    if old.exists():
        if target.exists():
            shutil.rmtree(old)
        else:
            old.rename(target)


def _build(settings: Settings, built: Path) -> None:
    copy = _layout(settings, built)
    copy.photo_dir.mkdir(parents=True)
    # The bulk of the photos, while the app writes
    _link_photos(settings.photo_dir, copy.photo_dir)
    with closing(_connect(settings.database_file)) as snapshot:
        with _write_lock(settings.database_file):
            # The photos written since, and the database as they stand, with no commit between
            _link_photos(settings.photo_dir, copy.photo_dir)
            _begin_reading(snapshot)
        # The app writes again, and the snapshot reads the database as it was under the lock.
        _copy_database(snapshot, copy.database_file)
    _sync(copy)


def _connect(database: Path) -> sqlite3.Connection:
    """A connection to the live database, with the app's busy timeout and journal. `mode=rw`
    never creates a database that is missing."""
    connection = sqlite3.connect(
        f"{database.as_uri()}?mode=rw",
        uri=True,
        timeout=BUSY_TIMEOUT_SECONDS,
        isolation_level=None,
    )
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


@contextmanager
def _write_lock(database: Path) -> Generator[None]:
    """Hold the database's write lock, which every write of the app waits for, up to
    BUSY_TIMEOUT_SECONDS, and change nothing."""
    with closing(_connect(database)) as connection:
        connection.execute("BEGIN IMMEDIATE")
        try:
            yield
        finally:
            connection.execute("ROLLBACK")


def _begin_reading(connection: sqlite3.Connection) -> None:
    """Begin a read transaction, whose snapshot stays as it is while other connections commit."""
    connection.execute("BEGIN")
    connection.execute("SELECT count(*) FROM sqlite_schema").fetchone()


def _copy_database(snapshot: sqlite3.Connection, copy: Path) -> None:
    """Copy the database as the snapshot's transaction reads it, which the online backup reads
    within, into a database with a rollback journal, which opens on its own, then end the read."""
    with closing(sqlite3.connect(copy)) as connection:
        snapshot.backup(connection)
        connection.execute("PRAGMA journal_mode = DELETE")
    snapshot.execute("ROLLBACK")


def _link_photos(photo_dir: Path, copy_dir: Path) -> None:
    """Link into `copy_dir` each photo of an account's folder that the copy lacks, and copy the
    photo where a link fails. A temporary file of a write is left out, and so is a photo deleted
    meanwhile: only a commit lets go of a photo, so no committed row names it."""
    for folder in account_folders(photo_dir).values():
        try:
            names = os.listdir(folder)
        except FileNotFoundError:
            continue
        into = copy_dir / folder.name
        into.mkdir(exist_ok=True)
        # One listing, rather than a look per photo, which the lock would wait for
        present = set(os.listdir(into))
        for name in names:
            if name.endswith(TEMPORARY_SUFFIX) or name in present:
                continue
            try:
                _link_or_copy(folder / name, into / name)
            except FileNotFoundError:
                continue


def _link_or_copy(source: Path, copy: Path) -> None:
    try:
        os.link(source, copy)
    except FileNotFoundError:
        raise
    except OSError:
        # Another file system, or one without hard links
        shutil.copyfile(source, copy)
        with copy.open("rb") as file:
            os.fsync(file.fileno())


def _sync(copy: Settings) -> None:
    """Sync the copy's database and its files' names, so that the swap puts in place no copy
    that a power cut could empty."""
    with copy.database_file.open("rb") as file:
        os.fsync(file.fileno())
    for folder in copy.photo_dir.iterdir():
        sync_directory(folder)
    sync_directory(copy.photo_dir)
    sync_directory(copy.data_dir)


def _swap(built: Path, target: Path, old: Path) -> None:
    """Put the built copy in place of the one at `target`, with renames, so that `target` holds
    a whole copy at every moment but the one between them."""
    if target.exists():
        target.rename(old)
    try:
        built.rename(target)
    except OSError:
        if old.exists():
            old.rename(target)
        raise
    sync_directory(target.parent)
    # What is left, the next run deletes.
    shutil.rmtree(old, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.backup",
        description="Write a copy of the data directory, its database and its photos, while the "
        "app serves, in place of the copy there. The copy holds every catalog in the clear.",
    )
    parser.add_argument(
        "directory",
        nargs="?",
        type=Path,
        help=f"where the copy goes; by default {BACKUP_DIR}/ in the data directory",
    )
    args = parser.parse_args()
    settings = open_settings()
    target = (args.directory or settings.data_dir / BACKUP_DIR).absolute()
    try:
        back_up(settings, target)
    except Refused as refusal:
        print(refusal, file=sys.stderr)
        return 1
    except (sqlite3.Error, OSError) as error:
        return report_failure(error, "backup")
    print(f"Wrote a copy of the data directory to {target}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
