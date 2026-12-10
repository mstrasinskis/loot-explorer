"""The ingestion: the chunks that it embeds, adds and deletes, what it prints, and its failures."""

import json
import shutil
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest
import respx
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings
from app.knowledge import chunking, ingest
from app.knowledge.chunking import ChunkSetting, chunk_library
from app.knowledge.ingest import chunk_id
from app.knowledge.store import VECTOR_TYPE, KnowledgeStore
from app.models import KnowledgeChunk
from tests.helpers import EMBEDDING_MODEL, EMBEDDING_USAGE, embeddings_body, vector
from tests.knowledge import (
    FAKE_EMBEDDINGS,
    LIBRARY,
    SETTING,
    embed_with_fake_vectors,
    ingest_library,
)

pytestmark = pytest.mark.anyio

COLUMNS = ("content", "document_path", "kind", "title", "section_path", "chunker_version")
OTHER_SETTING = ChunkSetting(size=1500)


@pytest.fixture
def library(tmp_path: Path) -> Path:
    """A copy of the fixture library, which a test may change."""
    return Path(shutil.copytree(LIBRARY, tmp_path / "knowledge"))


@pytest.fixture
async def ingested(
    db_engine: AsyncEngine,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    library: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The library copy, ingested once with fake vectors. Its requests and output are forgotten,
    and later requests get fake vectors too."""
    embeddings_route.mock(side_effect=embed_with_fake_vectors)
    assert await ingest_library(db_engine, make_settings(), library) == 0
    embeddings_route.reset()
    capsys.readouterr()


def sent_texts(route: respx.Route) -> list[list[str]]:
    return [json.loads(call.request.content)["input"] for call in route.calls]


async def stored_chunks(engine: AsyncEngine) -> dict[uuid.UUID, dict[str, str]]:
    """The content and the metadata columns of each row, by ID."""
    async with engine.connect() as connection:
        rows = await connection.execute(
            select(KnowledgeChunk.id, *(KnowledgeChunk.__table__.c[name] for name in COLUMNS))
        )
        return {row.id: {name: row._mapping[name] for name in COLUMNS} for row in rows}


def expected_chunks(
    library: Path, setting: ChunkSetting = SETTING, model: str = EMBEDDING_MODEL
) -> dict[uuid.UUID, dict[str, str]]:
    return {
        chunk_id(chunk, model): {"content": chunk.content, **chunk.metadata()}
        for chunk in chunk_library(library, setting)
    }


def summary(**counts: object) -> list[str]:
    """The summary lines, with zeros unless given."""
    values = {
        "documents": 0,
        "chunks": 0,
        "added": 0,
        "deleted": 0,
        "requests": 0,
        "tokens": 0,
        "cost": "0.000000",
    } | counts
    return [
        f"Documents: {values['documents']}",
        f"Chunks: {values['chunks']}",
        f"Added: {values['added']}",
        f"Deleted: {values['deleted']}",
        f"Requests: {values['requests']}",
        f"Tokens: {values['tokens']}",
        f"Cost: {values['cost']} cents",
    ]


async def test_the_first_run_embeds_every_chunk_as_a_document_and_stores_its_metadata(
    db_engine: AsyncEngine,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    library: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    embeddings_route.mock(side_effect=embed_with_fake_vectors)

    status = await ingest_library(db_engine, make_settings(), library)

    assert status == 0
    [body] = [json.loads(call.request.content) for call in embeddings_route.calls]
    assert body == {
        "model": EMBEDDING_MODEL,
        "input": [chunk.content for chunk in chunk_library(library, SETTING)],
        "input_type": "document",
    }
    assert await stored_chunks(db_engine) == expected_chunks(library)
    assert capsys.readouterr().out.splitlines() == summary(
        documents=3, chunks=8, added=8, requests=1, tokens=12, cost="0.000024"
    )


async def test_each_row_holds_the_vector_and_the_full_text_of_its_content(
    db_engine: AsyncEngine,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
) -> None:
    embeddings_route.mock(side_effect=embed_with_fake_vectors)

    await ingest_library(db_engine, make_settings())

    async with db_engine.connect() as connection:
        rows = await connection.execute(
            select(
                KnowledgeChunk.id,
                KnowledgeChunk.content,
                KnowledgeChunk.kind,
                KnowledgeChunk.embedding,
            )
        )
        rows = rows.all()
        indexed = await connection.execute(
            text("SELECT chunk_id, content, kind FROM knowledge_chunks_fts")
        )
        indexed = {uuid.UUID(chunk): (content, kind) for chunk, content, kind in indexed}
    assert len(rows) == 8
    for _, content, _, embedding in rows:
        # The column holds single precision.
        stored = np.frombuffer(embedding, dtype=VECTOR_TYPE)
        assert stored.tolist() == pytest.approx(FAKE_EMBEDDINGS.embed_query(content), rel=1e-6)
    assert indexed == {id_: (content, kind) for id_, content, kind, _ in rows}


@pytest.mark.usefixtures("ingested")
async def test_a_second_run_changes_nothing_and_sends_no_request(
    db_engine: AsyncEngine,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    library: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:

    status = await ingest_library(db_engine, make_settings(), library)

    assert status == 0
    assert not embeddings_route.called
    assert await stored_chunks(db_engine) == expected_chunks(library)
    assert capsys.readouterr().out.splitlines() == summary(documents=3, chunks=8)


def change_a_section(library: Path) -> None:
    wool = library / "wool-care.md"
    text = wool.read_text(encoding="utf-8").replace("Never wring it.", "Never wring or twist it.")
    wool.write_text(text, encoding="utf-8")


def remove_a_document(library: Path) -> None:
    (library / "battery-care.md").unlink()


def rename_a_document(library: Path) -> None:
    (library / "battery-care.md").rename(library / "phone-batteries.md")


def remove_the_help(library: Path) -> None:
    (library / "help" / "using-the-chat.md").unlink()


@pytest.mark.parametrize(
    ("change", "added", "deleted"),
    [
        (change_a_section, 1, 1),
        (remove_a_document, 0, 2),
        (rename_a_document, 2, 2),
        (remove_the_help, 0, 2),
    ],
)
@pytest.mark.usefixtures("ingested")
async def test_a_changed_library_embeds_only_its_new_chunks_and_deletes_the_old_ones(
    db_engine: AsyncEngine,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    library: Path,
    capsys: pytest.CaptureFixture[str],
    change: Callable[[Path], None],
    added: int,
    deleted: int,
) -> None:
    before = await stored_chunks(db_engine)
    change(library)

    status = await ingest_library(db_engine, make_settings(), library)

    assert status == 0
    after = expected_chunks(library)
    new = [chunk["content"] for id_, chunk in after.items() if id_ not in before]
    assert len(new) == added
    assert sent_texts(embeddings_route) == ([new] if new else [])
    assert await stored_chunks(db_engine) == after
    lines = capsys.readouterr().out.splitlines()
    assert (lines[2], lines[3]) == (f"Added: {added}", f"Deleted: {deleted}")


@pytest.mark.parametrize(
    "change", [{"setting": OTHER_SETTING}, {"model": "voyageai/voyage-4"}], ids=["setting", "model"]
)
@pytest.mark.usefixtures("ingested")
async def test_a_new_setting_or_model_replaces_every_chunk(
    db_engine: AsyncEngine,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    library: Path,
    capsys: pytest.CaptureFixture[str],
    change: dict[str, Any],
) -> None:

    status = await ingest_library(db_engine, make_settings(), library, **change)

    assert status == 0
    assert await stored_chunks(db_engine) == expected_chunks(library, **change)
    assert capsys.readouterr().out.splitlines() == summary(
        documents=3, chunks=8, added=8, deleted=8, requests=1, tokens=12, cost="0.000024"
    )


@pytest.mark.usefixtures("ingested")
async def test_a_new_chunker_revision_replaces_every_chunk(
    db_engine: AsyncEngine,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    library: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The same library gives the same texts, under the next revision's version.
    monkeypatch.setattr(chunking, "CHUNKER_REVISION", chunking.CHUNKER_REVISION + 1)

    status = await ingest_library(db_engine, make_settings(), library)

    assert status == 0
    assert await stored_chunks(db_engine) == expected_chunks(library)
    assert capsys.readouterr().out.splitlines() == summary(
        documents=3, chunks=8, added=8, deleted=8, requests=1, tokens=12, cost="0.000024"
    )


REPEATED_SECTION = (
    "---\ntitle: Ironing\ntags: [clothing]\n---\n\n"
    "## Linen\n\nIron it damp.\n\n## Wool\n\nSteam it.\n\n## Linen\n\nIron it damp.\n"
)


@pytest.mark.parametrize(
    ("text", "error"),
    [
        (REPEATED_SECTION, "ironing.md has two chunks with one text, in Linen."),
        (
            "# Ironing\n\nIron linen damp.\n",
            "ironing.md does not start with front matter between two --- lines.",
        ),
    ],
    ids=["two chunks with one text", "no front matter"],
)
@pytest.mark.usefixtures("ingested")
async def test_a_library_that_cannot_be_ingested_changes_nothing(
    db_engine: AsyncEngine,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    library: Path,
    capsys: pytest.CaptureFixture[str],
    text: str,
    error: str,
) -> None:
    before = await stored_chunks(db_engine)
    # Without the error, the run would delete this document's chunks.
    remove_a_document(library)
    (library / "ironing.md").write_text(text, encoding="utf-8")

    status = await ingest_library(db_engine, make_settings(), library)

    assert status == 1
    assert not embeddings_route.called
    assert await stored_chunks(db_engine) == before
    out, err = capsys.readouterr()
    assert err == f"Nothing was ingested: {error}\n"
    assert out.splitlines() == summary()


@pytest.mark.usefixtures("ingested")
async def test_a_failed_request_stops_the_ingestion_and_nothing_is_deleted(
    db_engine: AsyncEngine,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    library: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    before = await stored_chunks(db_engine)
    monkeypatch.setattr(ingest, "MAX_TEXTS_PER_REQUEST", 2)
    # The second request gets three vectors for its two texts.
    three_vectors = embeddings_body(vector(1), vector(1), vector(1), usage=EMBEDDING_USAGE)
    # respx calls a callable in the list too, which its types leave out.
    embeddings_route.mock(
        side_effect=[embed_with_fake_vectors, httpx.Response(200, json=three_vectors)]  # ty: ignore[invalid-argument-type]
    )

    status = await ingest_library(db_engine, make_settings(), library, OTHER_SETTING)

    assert status == 1
    assert [len(texts) for texts in sent_texts(embeddings_route)] == [2, 2]
    first_request = dict(list(expected_chunks(library, OTHER_SETTING).items())[:2])
    assert await stored_chunks(db_engine) == before | first_request
    out, err = capsys.readouterr()
    assert err == (
        "Embedding failed, so the ingestion stopped: "
        "OpenRouter returned 3 embeddings for 2 texts.\n"
    )
    assert out.splitlines() == summary(
        documents=3, chunks=8, added=2, requests=2, tokens=24, cost="0.000048"
    )


async def test_a_database_failure_prints_only_its_type(
    db_engine: AsyncEngine,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    detail = "Key (id)=(eafd06ff-0ded-4207-b3bf-dbf1df5211c8) already exists."

    async def fail(*args: object, **kwargs: object) -> None:
        raise IntegrityError("INSERT INTO knowledge_chunks", {}, Exception(detail))

    monkeypatch.setattr(KnowledgeStore, "ids", fail)

    status = await ingest_library(db_engine, make_settings())

    assert status == 1
    out, err = capsys.readouterr()
    assert err == "The database failed, so the ingestion stopped: IntegrityError\n"
    assert detail not in out + err
