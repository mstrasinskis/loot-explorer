"""The chunks of the knowledge-base library: the sections and their paths, the content, the kind
of a document, the split between paragraphs, and the documents that cannot be chunked."""

from pathlib import Path

import pytest

from app.knowledge.chunking import (
    CHUNKER_REVISION,
    ChunkSetting,
    LibraryError,
    chunk_document,
    chunk_library,
    kind_of,
)
from tests.knowledge import LIBRARY, SETTING

BATTERIES = "Title: Looking after phone batteries\nSection: {}\nTags: electronics, batteries\n\n"
WOOL = "Title: Caring for wool sweaters\nSection: {}\nTags: clothing, wool\n\n"
HELP = "Title: Using the chat\nSection: {}\nTags: help, chat\n\n"


def test_the_library_is_chunked_by_section_the_advice_by_path_then_the_help() -> None:
    chunks = chunk_library(LIBRARY, SETTING)

    assert [(chunk.document_path, chunk.section_path, chunk.content) for chunk in chunks] == [
        (
            "battery-care.md",
            "Charging",
            BATTERIES.format("Charging")
            + "Charge a phone between 20 and 80 percent. Heat wears out a lithium-ion battery"
            " faster than any charging habit.",
        ),
        (
            "battery-care.md",
            "Storing a spare phone",
            BATTERIES.format("Storing a spare phone")
            + "Store a spare phone half charged, in a cool place, and top it up every six months.",
        ),
        (
            # The text before the first header has no section.
            "wool-care.md",
            "",
            "Title: Caring for wool sweaters\nTags: clothing, wool\n\n"
            "Wool keeps its shape and warmth when it is washed rarely and gently.",
        ),
        (
            "wool-care.md",
            "Washing wool",
            WOOL.format("Washing wool")
            + "Wash wool by hand in cool water with a wool detergent. Never wring it.\n\n"
            "Rinse it in water of the same temperature, because a sudden change felts the fibers.",
        ),
        (
            "wool-care.md",
            "Drying wool",
            WOOL.format("Drying wool")
            + "Press the water out in a towel, then dry the sweater flat, away from heat and"
            " sunlight.",
        ),
        (
            "wool-care.md",
            "Drying wool > Drying on a rack",
            WOOL.format("Drying wool > Drying on a rack")
            + "A mesh rack lets air reach both sides of the sweater, so it dries evenly.",
        ),
        (
            "help/using-the-chat.md",
            "Sending a message",
            HELP.format("Sending a message")
            + "Type in the field at the foot of the page and press the arrow. Shift+Enter breaks"
            " a line.",
        ),
        (
            "help/using-the-chat.md",
            "Deleting a thing",
            HELP.format("Deleting a thing")
            + "The bin at the foot of a thing's card deletes it, after a confirmation. The chat"
            " never deletes a thing.",
        ),
    ]


def test_each_chunk_carries_its_title_its_kind_and_the_version_of_its_setting() -> None:
    chunks = chunk_library(LIBRARY, SETTING)

    assert SETTING.version == f"v{CHUNKER_REVISION}-500"
    assert {(chunk.document_path, chunk.kind, chunk.title) for chunk in chunks} == {
        ("battery-care.md", "advice", "Looking after phone batteries"),
        ("wool-care.md", "advice", "Caring for wool sweaters"),
        ("help/using-the-chat.md", "help", "Using the chat"),
    }
    assert chunks[5].metadata() == {
        "document_path": "wool-care.md",
        "kind": "advice",
        "title": "Caring for wool sweaters",
        "section_path": "Drying wool > Drying on a rack",
        "chunker_version": SETTING.version,
    }
    assert chunks[-1].metadata() == {
        "document_path": "help/using-the-chat.md",
        "kind": "help",
        "title": "Using the chat",
        "section_path": "Deleting a thing",
        "chunker_version": SETTING.version,
    }


def test_a_document_under_help_is_help_and_any_other_is_advice() -> None:
    assert kind_of("help/using-the-chat.md") == "help"
    assert kind_of("wool-care.md") == "advice"
    # Only the directory counts, not the name.
    assert kind_of("helpful-habits.md") == "advice"


def test_a_long_section_is_split_between_its_paragraphs() -> None:
    def washing(size: int) -> list[str]:
        chunks = chunk_document(LIBRARY / "wool-care.md", LIBRARY, ChunkSetting(size=size))
        return [chunk.content for chunk in chunks if chunk.section_path == "Washing wool"]

    # 70 and 84 characters, 156 with the blank line between them
    first = "Wash wool by hand in cool water with a wool detergent. Never wring it."
    second = "Rinse it in water of the same temperature, because a sudden change felts the fibers."
    header = WOOL.format("Washing wool")
    assert washing(156) == [header + first + "\n\n" + second]
    assert washing(155) == [header + first, header + second]
    # A paragraph longer than the size stays whole.
    assert washing(60) == [header + first, header + second]


def test_a_heading_ends_the_deeper_ones_and_only_blank_lines_end_a_paragraph(
    tmp_path: Path,
) -> None:
    path = tmp_path / "doc.md"
    path.write_text(
        "---\ntitle: Care\ntags: [care]\n---\n"
        "# Care\n## Wool\n### Drying\n\n  Lay it flat.\n- Away from heat\n\n\n\nTurn it.\n"
        "## Linen\n#### Ironing\nIron it damp.\n",
        encoding="utf-8",
    )

    chunks = chunk_document(path, tmp_path, SETTING)

    # A heading without text below it makes no chunk, and a fourth level is text.
    assert [(chunk.section_path, chunk.content.split("\n\n", 1)[1]) for chunk in chunks] == [
        ("Care > Wool > Drying", "Lay it flat.\n- Away from heat\n\nTurn it."),
        ("Care > Linen", "#### Ironing\nIron it damp."),
    ]


NO_FRONT_MATTER = "doc.md does not start with front matter between two --- lines."
NO_TAGS = "doc.md has no tags, as a list such as [clothing, wool]."


@pytest.mark.parametrize(
    ("text", "error"),
    [
        ("# Care\n\nText.\n", NO_FRONT_MATTER),
        ("---\ntitle: Care\ntags: [care]\n\nText.\n", NO_FRONT_MATTER),
        ("---\ntags: [care]\n---\nText.\n", "doc.md has no title."),
        ("---\ntitle:\ntags: [care]\n---\nText.\n", "doc.md has no title."),
        ("---\ntitle: Care\n---\nText.\n", NO_TAGS),
        ("---\ntitle: Care\ntags: care, wool\n---\nText.\n", NO_TAGS),
        ("---\ntitle: Care\ntags: [ ]\n---\nText.\n", NO_TAGS),
        ("---\ntitle: Care\ntags: [care, , wool]\n---\nText.\n", "doc.md has an empty tag."),
        (
            "---\ntitle: Care\nauthor: Me\ntags: [care]\n---\nText.\n",
            "doc.md has an unexpected front matter line: 'author: Me'",
        ),
        (
            "---\ntitle: Care\ntitle: Wool\ntags: [care]\n---\nText.\n",
            "doc.md has an unexpected front matter line: 'title: Wool'",
        ),
        ("---\ntitle: Care\ntags: [care]\n---\n\n# Care\n", "doc.md has no text."),
    ],
)
def test_a_document_that_cannot_be_chunked_raises(tmp_path: Path, text: str, error: str) -> None:
    path = tmp_path / "doc.md"
    path.write_text(text, encoding="utf-8")

    with pytest.raises(LibraryError) as raised:
        chunk_document(path, tmp_path, SETTING)

    assert str(raised.value) == error


def test_a_library_without_markdown_documents_raises(tmp_path: Path) -> None:
    library = tmp_path / "knowledge"
    library.mkdir()
    (library / "notes.txt").write_text("Not a library document.", encoding="utf-8")

    with pytest.raises(LibraryError) as raised:
        chunk_library(library, SETTING)

    assert str(raised.value) == "knowledge/ holds no Markdown documents."
