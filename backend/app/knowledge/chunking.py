"""The knowledge-base library, read from knowledge/ and split into chunks for the store. It has
two kinds of document: the advice on belongings, in knowledge/ itself, and the help with the app,
in knowledge/help/, which the search tells apart by the chunk's `kind`."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from app.config import BACKEND_DIR

LIBRARY_DIR = BACKEND_DIR / "knowledge"
# The subdirectory of the help with the app, under the library directory
HELP_DIR_NAME = "help"

# What a document is about: `advice` on belongings, or `help` with using the app
Kind = Literal["advice", "help"]
KINDS: tuple[Kind, ...] = ("advice", "help")

# Bump it when the same library and setting would give other chunks, such as after a change of
# the content's format, so that the ingestion replaces every chunk.
CHUNKER_REVISION = 2

# A heading of the first three levels, on a stripped line: its #s, then its name
HEADING = re.compile(r"(#{1,3}) +(.+)")
SECTION_SEPARATOR = " > "
PARAGRAPH_SEPARATOR = "\n\n"
# Blank lines between paragraphs, once the lines are stripped
PARAGRAPH_BREAK = re.compile(r"\n{2,}")


class LibraryError(Exception):
    """A library document that cannot be chunked."""


@dataclass(frozen=True)
class ChunkSetting:
    """How long the text of a chunk may be, in characters, besides the title, the section path
    and the tags that its content starts with."""

    size: int

    @property
    def version(self) -> str:
        return f"v{CHUNKER_REVISION}-{self.size}"


# The search eval scored this and 500 the same, as docs/architecture.md records under "Chunking".
CHUNK_SETTING = ChunkSetting(size=1500)


@dataclass(frozen=True)
class Chunk:
    """A piece of a library document, as the store keeps it."""

    # Relative to the library directory: `help/…` for the help with the app
    document_path: str
    kind: Kind
    title: str
    # The headings above the chunk, joined with SECTION_SEPARATOR. Empty before the first one.
    section_path: str
    chunker_version: str
    # What is embedded and indexed for full text: the title, the section path and the tags,
    # then the chunk's text.
    content: str

    def metadata(self) -> dict[str, str]:
        """The store's metadata columns."""
        return {
            "document_path": self.document_path,
            "kind": self.kind,
            "title": self.title,
            "section_path": self.section_path,
            "chunker_version": self.chunker_version,
        }


def _read_front_matter(text: str, path: str) -> tuple[str, list[str], str]:
    """The title, the tags and the body of a document that starts with its front matter:

    ---
    title: Washing, drying and storing wool knitwear
    tags: [clothing, wool, knitwear]
    ---
    """
    lines = text.split("\n")
    if lines[0] != "---" or "---" not in lines[1:]:
        raise LibraryError(f"{path} does not start with front matter between two --- lines.")
    end = lines.index("---", 1)
    fields: dict[str, str] = {}
    for line in lines[1:end]:
        key, colon, value = line.partition(":")
        if not colon or key not in ("title", "tags") or key in fields:
            raise LibraryError(f"{path} has an unexpected front matter line: {line!r}")
        fields[key] = value.strip()
    title = fields.get("title", "")
    if not title:
        raise LibraryError(f"{path} has no title.")
    tags_value = fields.get("tags", "")
    if not (tags_value.startswith("[") and tags_value.endswith("]") and tags_value[1:-1].strip()):
        raise LibraryError(f"{path} has no tags, as a list such as [clothing, wool].")
    tags = [tag.strip() for tag in tags_value[1:-1].split(",")]
    if not all(tags):
        raise LibraryError(f"{path} has an empty tag.")
    return title, tags, "\n".join(lines[end + 1 :])


def _sections(body: str) -> list[tuple[str, list[str]]]:
    """The sections of a document's body, in its order, each with its path, the headings of the
    first three levels above it, and its paragraphs, with every line stripped. A heading without
    text below it makes no section."""
    sections: list[tuple[str, list[str]]] = [("", [])]
    headings: list[tuple[int, str]] = []
    for line in (line.strip() for line in body.split("\n")):
        if heading := HEADING.fullmatch(line):
            level = len(heading[1])
            headings = [*(above for above in headings if above[0] < level), (level, heading[2])]
            sections.append((SECTION_SEPARATOR.join(name for _, name in headings), []))
        else:
            sections[-1][1].append(line)
    return [
        (path, PARAGRAPH_BREAK.split(text))
        for path, lines in sections
        if (text := "\n".join(lines).strip())
    ]


def _pieces(paragraphs: list[str], size: int) -> list[str]:
    """The paragraphs, in their order, joined into pieces of at most `size` characters. A
    paragraph longer than that is a piece of its own."""
    pieces = [paragraphs[0]]
    for paragraph in paragraphs[1:]:
        joined = pieces[-1] + PARAGRAPH_SEPARATOR + paragraph
        if len(joined) <= size:
            pieces[-1] = joined
        else:
            pieces.append(paragraph)
    return pieces


def chunk_document(path: Path, library_dir: Path, setting: ChunkSetting) -> list[Chunk]:
    """The chunks of one document, in its order: one for each section, under the headings that
    keep its path, and more for a section longer than the setting's size, split between its
    paragraphs."""
    document_path = path.relative_to(library_dir).as_posix()
    kind = kind_of(document_path)
    title, tags, body = _read_front_matter(path.read_text(encoding="utf-8"), document_path)
    chunks: list[Chunk] = []
    for section_path, paragraphs in _sections(body):
        header = [f"Title: {title}"]
        if section_path:
            header.append(f"Section: {section_path}")
        header.append(f"Tags: {', '.join(tags)}")
        chunks.extend(
            Chunk(
                document_path=document_path,
                kind=kind,
                title=title,
                section_path=section_path,
                chunker_version=setting.version,
                content="\n".join(header) + "\n\n" + piece,
            )
            for piece in _pieces(paragraphs, setting.size)
        )
    if not chunks:
        raise LibraryError(f"{document_path} has no text.")
    return chunks


def kind_of(document_path: str) -> Kind:
    """What a document is about, by where it lies: the help with the app in help/, the advice
    on belongings in the library directory itself."""
    return "help" if document_path.startswith(f"{HELP_DIR_NAME}/") else "advice"


def chunk_library(library_dir: Path, setting: ChunkSetting) -> list[Chunk]:
    """The chunks of every Markdown document in the library directory, the advice by path, then
    the help in help/, by path."""
    paths = sorted(library_dir.glob("*.md")) + sorted((library_dir / HELP_DIR_NAME).glob("*.md"))
    if not paths:
        raise LibraryError(f"{library_dir.name}/ holds no Markdown documents.")
    return [chunk for path in paths for chunk in chunk_document(path, library_dir, setting)]
