"""Reading an uploaded archive: the checks before anything is unpacked, then the document and the
photos, each an entry found by its name in the archive, which never becomes a path on the server.

Every function here reads the file, so the import runs them in a worker thread.
"""

import io
import struct
import zipfile
import zlib
from dataclasses import dataclass
from typing import BinaryIO

from app.archive.document import DOCUMENT_NAME, MAX_DOCUMENT_BYTES, MAX_ENTRIES
from app.errors import ApiError

# The end of central directory record, which closes every ZIP: its signature and its size without
# its comment
_END_SIGNATURE = b"PK\x05\x06"
_END_SIZE = 22
# The locator of a ZIP64 end record, which stands right before the end record
_ZIP64_LOCATOR = b"PK\x06\x07"
_ZIP64_LOCATOR_SIZE = 20
# As far back from the file's end as zipfile looks for the end record, behind a comment of any
# length, with the locator before it
_TAIL_BYTES = _ZIP64_LOCATOR_SIZE + _END_SIZE + (1 << 16)
# The central directory's bytes at most: an entry takes 46 and its name and extra fields.
_MAX_DIRECTORY_BYTES = MAX_ENTRIES * 1024
_READABLE_METHODS = {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
_ENCRYPTED = 0x1
# What zipfile and zlib raise for a file that is no ZIP, or a damaged one
_DAMAGED = (zipfile.BadZipFile, zlib.error, EOFError, OSError, ValueError, struct.error)


def not_an_archive() -> ApiError:
    return ApiError("not_an_archive", "The file is not a ZIP archive, or a damaged one.")


def archive_too_large(what: str) -> ApiError:
    return ApiError("archive_too_large", f"The archive holds {what} than an import takes.")


@dataclass
class Archive:
    """An archive that passed the checks of its size, with the folder of its document."""

    zip: zipfile.ZipFile
    # '' for the archive's root, or the one folder that holds the document, such as an archive
    # that a person unpacked and packed again holds
    folder: str

    def entry(self, name: str) -> zipfile.ZipInfo | None:
        """The entry of `name`, in the document's folder, or None."""
        try:
            return self.zip.getinfo(self.folder + name)
        except KeyError:
            return None


def open_archive(file: BinaryIO, max_unpacked_bytes: int) -> Archive:
    """The archive in `file`, once its entries and their unpacked sizes are within the limits, by
    what its central directory declares. Reading an entry stops at its declared size, and a
    longer one fails its CRC, so the declared sizes hold.

    Raises 400 `not_an_archive`, 413 `archive_too_large` or 400 `missing_catalog`.
    """
    _check_directory(file)
    try:
        archive = zipfile.ZipFile(file)
    except _DAMAGED:
        raise not_an_archive() from None
    entries = archive.infolist()
    if len(entries) > MAX_ENTRIES:
        raise archive_too_large("more files")
    if sum(entry.file_size for entry in entries) > max_unpacked_bytes:
        raise archive_too_large("more bytes, unpacked,")
    folder = _document_folder(archive.namelist())
    if folder is None:
        raise ApiError("missing_catalog", f"The archive holds no {DOCUMENT_NAME}.")
    return Archive(archive, folder)


def _check_directory(file: BinaryIO) -> None:
    """Refuse an archive whose central directory declares more entries or bytes than an import
    takes, before zipfile reads every entry of it into memory. A count or size that does not fit
    the record, which a ZIP64 archive gives as 0xFFFF and 0xFFFFFFFF, is beyond the limits. So
    is an archive with a ZIP64 end record, whatever its end record declares: zipfile takes the
    directory's size from the ZIP64 record wherever its locator stands before the end record,
    and no archive within the limits needs one."""
    size = file.seek(0, io.SEEK_END)
    file.seek(max(0, size - _TAIL_BYTES))
    tail = file.read()
    at = tail.rfind(_END_SIGNATURE)
    if at < 0 or len(tail) - at < _END_SIZE:
        raise not_an_archive()
    entries, directory_bytes = struct.unpack_from("<HI", tail, at + 10)
    if entries > MAX_ENTRIES or directory_bytes > _MAX_DIRECTORY_BYTES:
        raise archive_too_large("more files")
    if at >= _ZIP64_LOCATOR_SIZE and tail.startswith(_ZIP64_LOCATOR, at - _ZIP64_LOCATOR_SIZE):
        raise archive_too_large("more files")


def _document_folder(names: list[str]) -> str | None:
    """'' when the document is at the archive's root, else the one top folder that holds it, or
    None."""
    if DOCUMENT_NAME in names:
        return ""
    folders = {
        name.removesuffix(DOCUMENT_NAME)
        for name in names
        if name.endswith(f"/{DOCUMENT_NAME}") and name.count("/") == 1
    }
    return folders.pop() if len(folders) == 1 else None


def read_entry(archive: Archive, entry: zipfile.ZipInfo) -> bytes:
    """The unpacked bytes of an entry, stored or deflated and not encrypted, or 400
    `not_an_archive`."""
    if entry.compress_type not in _READABLE_METHODS or entry.flag_bits & _ENCRYPTED:
        raise ApiError(
            "not_an_archive", "An entry of the archive is encrypted, or packed in another way."
        )
    try:
        return archive.zip.read(entry)
    except (*_DAMAGED, NotImplementedError, RuntimeError):
        raise not_an_archive() from None


def read_document(archive: Archive) -> bytes:
    """The bytes of `catalog.json`, within MAX_DOCUMENT_BYTES, or 413 `archive_too_large`."""
    entry = archive.entry(DOCUMENT_NAME)
    assert entry is not None  # open_archive() found it
    if entry.file_size > MAX_DOCUMENT_BYTES:
        raise archive_too_large(f"a larger {DOCUMENT_NAME}")
    return read_entry(archive, entry)
