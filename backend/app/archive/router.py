"""The routes of the catalog's archive: the export, which streams it, and the import, which reads
one into the catalog (ADR-0033)."""

import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Annotated

from anyio import to_thread
from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app.archive.export import archive_chunks, read_catalog
from app.archive.imports import import_catalog
from app.archive.schemas import CatalogImport
from app.auth.dependencies import AccountKey, CurrentAccount, current_account, require_client_header
from app.catalog.photo_deletions import delete_queued_photos
from app.catalog.photos import PhotoStoreDep
from app.db import SessionDep, SessionmakerDep
from app.dependencies import SettingsDep, UsageRecorder
from app.errors import ErrorCode, error_responses
from app.llm.embeddings import EmbeddingsDep
from app.request_limit import within_request_limit
from app.schemas import Usage

router = APIRouter()

EXPORT_PATH = "/api/catalog/export"
# The one route whose body may be larger than an upload's, up to MAX_IMPORT_BYTES (app/main.py)
IMPORT_PATH = "/api/catalog/import"
ARCHIVE_TYPE = "application/zip"


@router.get(
    EXPORT_PATH,
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "The archive of the catalog, a ZIP of `catalog.json` and the photos, "
            "unsealed",
            "content": {ARCHIVE_TYPE: {"schema": {"type": "string", "format": "binary"}}},
        },
        **error_responses("unauthorized", "forbidden"),
    },
    dependencies=[Depends(require_client_header)],
)
async def export_catalog(
    request: Request,
    account: CurrentAccount,
    key: AccountKey,
    session: SessionDep,
    photos: PhotoStoreDep,
) -> StreamingResponse:
    """The account's catalog as an archive to download: the items with their fields, notes,
    functions and photos, and the notes about the person, unsealed and without a key. The Before
    you buy sessions, the verdicts of the search for replaceable things, the conversation and the
    usage stay out.

    The archive is built as it streams, never on the server's disk, and no cache keeps it. A
    photo deleted with its item while the archive streams is left out with its item's link to
    it."""
    catalog = await read_catalog(session, key, account.id)
    log = request.state.log_fields
    log["export_items"] = len(catalog.items)
    log["export_photos"] = 0
    name = f"loot-explorer-catalog-{datetime.now(UTC).date().isoformat()}.zip"
    return StreamingResponse(
        archive_chunks(catalog, photos, key, account.id, log),
        media_type=ARCHIVE_TYPE,
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'attachment; filename="{name}"',
        },
    )


def _billed_in_all(usages: Sequence[Usage], model: str) -> Usage | None:
    """What the import's embeddings billed in all, under the embedding model's name, or None
    when nothing was billed."""
    if not usages:
        return None
    return Usage(
        model=model,
        prompt_tokens=sum(usage.prompt_tokens for usage in usages),
        completion_tokens=sum(usage.completion_tokens for usage in usages),
        total_tokens=sum(usage.total_tokens for usage in usages),
        # Each usage has six decimals, and adding floats puts noise below them.
        cost_cents=round(sum(usage.cost_cents for usage in usages), 6),
    )


@router.post(
    IMPORT_PATH,
    responses=error_responses(
        "unauthorized",
        "forbidden",
        "not_an_archive",
        "missing_catalog",
        "invalid_catalog",
        "unsupported_catalog_version",
        "too_many_notes",
        "archive_too_large",
        "request_too_large",
        "rate_limited",
    ),
    dependencies=[
        Depends(require_client_header),
        Depends(current_account),
        Depends(within_request_limit),
    ],
    openapi_extra={
        "requestBody": {
            "required": True,
            "description": "An archive that *Export catalog* wrote, up to MAX_IMPORT_BYTES",
            "content": {ARCHIVE_TYPE: {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
async def import_archive(
    request: Request,
    account: CurrentAccount,
    key: AccountKey,
    session: SessionDep,
    photos: PhotoStoreDep,
    embeddings: EmbeddingsDep,
    settings: SettingsDep,
    record_usage: UsageRecorder,
    background_tasks: BackgroundTasks,
    open_session: SessionmakerDep,
    replace: Annotated[
        bool,
        Query(
            description="Whether the archive takes the place of the catalog: its items are "
            "deleted, with their photos, their notes and the verdicts on them, and the archive's "
            "notes about the person replace the catalog's, in the transaction that adds the "
            "archive's. The conversation, the Before you buy sessions and the usage stay."
        ),
    ] = False,
) -> CatalogImport:
    """Add the items of an archive that *Export catalog* wrote to the catalog, each as a new one,
    so that an archive imported twice adds its items twice, with their notes, functions and
    photos, and the notes about the person that the catalog lacks, after its own. With `replace`,
    they take the place of the catalog's items and notes about the person instead, so that an
    archive restores the catalog that it was exported from, under new IDs.

    The archive is checked whole before anything is written, as a save checks an item, and a
    photo as `PUT /api/items/{id}/photo` checks one, with no privacy check: a refused archive
    changes nothing. Then the items and their functions are embedded again, which spends credits;
    a failed embedding keeps the items, with `embedded` false. The body is the archive itself,
    read after the sign-in's check into a temporary file that has no name on the disk and goes
    with the request."""
    log = request.state.log_fields
    usages: list[Usage] = []

    async def record(usage: Usage, error_code: ErrorCode | None) -> None:
        usages.append(usage)
        await record_usage("embedding", usage, error_code)

    with tempfile.TemporaryFile() as file:
        async for chunk in request.stream():
            await to_thread.run_sync(file.write, chunk)
        imported = await import_catalog(
            file,
            session,
            key,
            account.id,
            photos,
            embeddings,
            settings,
            record,
            log,
            replace=replace,
        )
    if replace:
        background_tasks.add_task(delete_queued_photos, open_session, photos, account.id)
    return CatalogImport(
        items=imported.items,
        person_notes=imported.person_notes,
        embedded=imported.embedded,
        usage=_billed_in_all(usages, embeddings.model),
    )
