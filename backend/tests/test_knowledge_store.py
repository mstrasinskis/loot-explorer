"""The knowledge-base store on SQLite: the full-text query of a question, the FTS5 index under
Porter stemming, the vectors compared in numpy, and the fusion of the two rankings."""

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from app.knowledge.chunking import Chunk, Kind
from app.knowledge.search import fuse
from app.knowledge.store import RRF_K, KnowledgeStore, full_text_query

pytestmark = pytest.mark.anyio


def chunk(content: str, kind: Kind = "advice") -> Chunk:
    return Chunk(
        document_path="help/app.md" if kind == "help" else "care.md",
        kind=kind,
        title="A title",
        section_path="",
        chunker_version="v-test",
        content=content,
    )


async def store_of(
    db_engine: AsyncEngine, *chunks: tuple[Chunk, list[float]]
) -> tuple[KnowledgeStore, list[uuid.UUID]]:
    store = KnowledgeStore(db_engine)
    ids = [uuid.uuid4() for _ in chunks]
    await store.add(
        [(id_, piece, vector) for id_, (piece, vector) in zip(ids, chunks, strict=True)]
    )
    return store, ids


@pytest.mark.parametrize(
    ("question", "query"),
    [
        ("How do I wash a wool sweater?", '"wash" "wool" "sweater"'),
        # Query syntax is only words: no operator, column, prefix or phrase of FTS5's
        (
            'wool OR "silk" NEAR(cotton) content:linen dry* -iron',
            '"wool" "silk" "near" "cotton" "content" "linen" "dry" "iron"',
        ),
        (
            "Waschen Sie Wolle kalt, s'il vous plaît",
            '"waschen" "sie" "wolle" "kalt" "il" "vous" "plaît"',
        ),
        ("What is it?", None),
        ("", None),
    ],
)
def test_the_query_holds_the_questions_words_but_the_stop_words_each_quoted(
    question: str, query: str | None
) -> None:
    assert full_text_query(question) == query


async def test_a_word_matches_the_other_forms_of_its_stem(db_engine: AsyncEngine) -> None:
    store, [washing, other] = await store_of(
        db_engine,
        (chunk("Washing sweaters by hand keeps their shape."), [1.0, 0.0]),
        (chunk("Store boots with cedar trees."), [0.0, 1.0]),
    )

    assert await store.matching("How should a sweater be washed?", 20) == [washing]
    assert await store.matching("the boot", 20) == [other]


async def test_a_match_needs_every_word_and_stays_within_its_kind(db_engine: AsyncEngine) -> None:
    store, [wool, help_wool] = await store_of(
        db_engine,
        (chunk("Wool dries flat."), [1.0, 0.0]),
        (chunk("Add the wool sweater from a photo.", kind="help"), [0.0, 1.0]),
    )

    assert set(await store.matching("wool", 20)) == {wool, help_wool}
    assert await store.matching("wool sweater", 20) == [help_wool]
    assert await store.matching("wool", 20, "advice") == [wool]
    assert await store.matching("wool silk", 20) == []
    assert await store.matching("how is it", 20) == []


async def test_the_full_text_ranks_the_closer_match_first_and_keeps_to_its_depth(
    db_engine: AsyncEngine,
) -> None:
    store, [once, often] = await store_of(
        db_engine,
        (chunk("Linen and cotton and wool and silk, and the care of each of them."), [1.0, 0.0]),
        (chunk("Linen. Linen wrinkles; linen breathes."), [0.0, 1.0]),
    )

    assert await store.matching("linen", 20) == [often, once]
    assert await store.matching("linen", 1) == [often]


async def test_the_nearest_vectors_come_first_and_a_zero_vector_last(
    db_engine: AsyncEngine,
) -> None:
    store, [far, zero, near, opposite] = await store_of(
        db_engine,
        (chunk("far"), [0.0, 1.0]),
        (chunk("zero"), [0.0, 0.0]),
        (chunk("near"), [3.0, 0.5]),
        (chunk("opposite"), [-1.0, 0.0]),
    )

    assert await store.nearest([1.0, 0.0], 20) == [near, far, opposite, zero]
    assert await store.nearest([1.0, 0.0], 2) == [near, far]


async def test_the_read_keeps_the_order_of_the_ids_and_skips_a_missing_one(
    db_engine: AsyncEngine,
) -> None:
    store, [first, second] = await store_of(
        db_engine, (chunk("first"), [1.0, 0.0]), (chunk("second"), [0.0, 1.0])
    )

    rows = await store.read([second, uuid.uuid4(), first])

    assert [(row.id, row.content) for row in rows] == [(second, "second"), (first, "first")]


async def test_a_deleted_chunk_leaves_both_channels(db_engine: AsyncEngine) -> None:
    store, [kept, deleted] = await store_of(
        db_engine,
        (chunk("Wool dries flat."), [1.0, 0.0]),
        (chunk("Wool pills less when washed inside out."), [0.9, 0.1]),
    )

    await store.delete([deleted])

    assert await store.ids() == {kept}
    assert await store.matching("wool", 20) == [kept]
    assert await store.nearest([1.0, 0.0], 20) == [kept]


def test_the_fusion_ranks_a_chunk_of_both_rankings_above_the_top_of_one() -> None:
    both, vector_only, text_only, last = (uuid.uuid4() for _ in range(4))

    fused = fuse([vector_only, both, last], [text_only, both])

    # 1/61 + 1/61 for `both`, against 1/60 for the first of each ranking
    assert 2 / (RRF_K + 1) > 1 / RRF_K
    # Of the two with one score, the one met first comes first
    assert fused == [both, vector_only, text_only, last]


def test_the_fusion_of_one_ranking_keeps_its_order() -> None:
    ranking = [uuid.uuid4() for _ in range(3)]

    assert fuse(ranking, []) == ranking
