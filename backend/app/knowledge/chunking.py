"""The knowledge-base library, read from knowledge/ and split into chunks for the store. It has
two kinds of document: the advice on belongings, in knowledge/ itself, and the help with the app,
in knowledge/help/, which the search tells apart by the chunk's `kind`."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from app.config import BACKEND_DIR

LIBRARY_DIR = BACKEND_DIR / "knowledge"
# The subdirectory of the help with the app, under the library directory
HELP_DIR_NAME = "help"

# What a document is about: `advice` on belongings, or `help` with using the app
Kind = Literal["advice", "help"]
KINDS: tuple[Kind, ...] = ("advice", "help")

# Bump it when the same library and setting would give other chunks, such as after a change of
# the content's format, so that the ingestion replaces every chunk.
CHUNKER_REVISION = 1

HEADERS = (("#", "h1"), ("##", "h2"), ("###", "h3"))
SECTION_SEPARATOR = " > "


class LibraryError(Exception):
    """A library document that cannot be chunked."""


@dataclass(frozen=True)
class ChunkSetting:
    """How long the chunks of a section may be, in characters, and how much the next one
    repeats."""

    size: int
    overlap: int

    @property
    def version(self) -> str:
        return f"v{CHUNKER_REVISION}-{self.size}-{self.overlap}"


# The search eval scored this and 500 with 50 the same, as docs/architecture.md records under
# "Chunking".
CHUNK_SETTING = ChunkSetting(size=1500, overlap=150)


@dataclass(frozen=True)
class Chunk:
    """A piece of a library document, as the store keeps it."""

    # Relative to the library directory: `help/…` for the help with the app
    document_path: str
    kind: Kind
    title: str
    # The headers above the chunk, joined with SECTION_SEPARATOR. Empty before the first header.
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


def chunk_document(path: Path, library_dir: Path, setting: ChunkSetting) -> list[Chunk]:
    """The chunks of one document, in its order.

    The header splitter cuts the document into sections and keeps the headers above each. A
    longer section is split again, with overlap.
    """
    document_path = path.relative_to(library_dir).as_posix()
    kind = kind_of(document_path)
    title, tags, body = _read_front_matter(path.read_text(encoding="utf-8"), document_path)
    sections = MarkdownHeaderTextSplitter(headers_to_split_on=list(HEADERS)).split_text(body)
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=setting.size, chunk_overlap=setting.overlap
    )
    chunks: list[Chunk] = []
    for section in sections:
        section_path = SECTION_SEPARATOR.join(
            section.metadata[name] for _, name in HEADERS if name in section.metadata
        )
        header = [f"Title: {title}"]
        if section_path:
            header.append(f"Section: {section_path}")
        header.append(f"Tags: {', '.join(tags)}")
        # The header splitter strips every line and joins paragraphs with "  \n", a Markdown
        # line break. The blank lines between paragraphs come back, so that the second split
        # prefers them.
        text = section.page_content.replace("  \n", "\n\n")
        chunks.extend(
            Chunk(
                document_path=document_path,
                kind=kind,
                title=title,
                section_path=section_path,
                chunker_version=setting.version,
                content="\n".join(header) + "\n\n" + piece,
            )
            for piece in splitter.split_text(text)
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
