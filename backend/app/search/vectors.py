"""The vectors of an item, in its row: the item's embedding, made from its text, for the catalog
search and the duplicate check, and the embedding of each function, by which the items that share
a function are found (ADR-0022), each in a column of its own, so that a search reads only the
vectors it compares. `items.embedding_model` names the model that made them, so that the vectors
of another model show as stale without reading them.

Every writer locks the item's row and fits its vectors to the item as it is then, so that a vector
never belongs to a text that the item no longer has. The searches read an account's vectors of one
model at once, and compare them as matrices in numpy.
"""

import json
import math
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.content import load_content
from app.db import lock_database
from app.models import Item, Note
from app.search.template import TEMPLATE_VERSION, render, text_hash

# The provider's vectors arrive as 32-bit floats, and the item keeps them as 8-bit integers, a
# quarter of the size, which changed no search's results on the seed (docs/testing.md, the vectors
# eval).
_STORED = np.dtype("i1")


def quantize(vector: Sequence[float] | np.ndarray) -> np.ndarray:
    """A vector as the item keeps it: scaled so that its largest value is 127, then rounded to
    8-bit integers. The cosine ignores the scale, so nothing keeps it. A zero vector stays zero,
    and a vector already kept stays as it is."""
    values = np.asarray(vector, dtype=np.float32)
    largest = float(np.abs(values).max()) if values.size else 0.0
    return np.round(values * (127 / largest if largest else 0.0)).astype(_STORED)


@dataclass
class ItemVectors:
    """An item's vectors."""

    # The item's embedding, with the hash of the text it was made from and the template's version,
    # and below the functions', each as `quantize()` keeps it
    embedding: np.ndarray | None = None
    text_hash: bytes | None = None
    template_version: int | None = None
    # The embedding of each function, by its text, in the order of the item's functions
    functions: dict[str, np.ndarray] = field(default_factory=dict)

    def is_current(self, text: str) -> bool:
        """Whether the item's embedding was made from `text` with the current template."""
        return self.embedding is not None and (self.text_hash, self.template_version) == (
            text_hash(text),
            TEMPLATE_VERSION,
        )

    def set_embedding(self, vector: Sequence[float], text: str) -> None:
        self.embedding = quantize(vector)
        self.text_hash, self.template_version = text_hash(text), TEMPLATE_VERSION

    def set_function(self, text: str, vector: Sequence[float]) -> None:
        self.functions[text] = quantize(vector)

    def fit_embedding(self, text: str) -> bool:
        """Drop the item's embedding unless it was made from `text`, and return whether it did."""
        if self.embedding is None or self.is_current(text):
            return False
        self.embedding = self.text_hash = self.template_version = None
        return True

    def fit_functions(self, functions: Sequence[str]) -> bool:
        """Keep the embeddings of the item's `functions` alone, in their order, and return whether
        that changed anything."""
        fitted = {text: self.functions[text] for text in functions if text in self.functions}
        if list(fitted) == list(self.functions):
            return False
        self.functions = fitted
        return True


Column = Literal["embedding", "function_embeddings"]


@dataclass(frozen=True)
class StoredVectors:
    """An item's vectors as its row holds them, a column each, None for none: the item's
    embedding, and its functions'."""

    embedding: bytes | None = None
    function_embeddings: bytes | None = None


def _pack(header: object, rows: Sequence[np.ndarray]) -> bytes:
    """The length of a JSON header as four bytes, the header, which names the rows, and the rows
    as 8-bit integers."""
    encoded = json.dumps(header, separators=(",", ":")).encode()
    return len(encoded).to_bytes(4, "big") + encoded + np.asarray(rows, dtype=_STORED).tobytes()


def _unpack(packed: bytes) -> tuple[Any, np.ndarray]:
    """The header and the rows, as one array, of what `_pack()` packed."""
    size = int.from_bytes(packed[:4], "big")
    return json.loads(packed[4 : 4 + size]), np.frombuffer(packed[4 + size :], dtype=_STORED)


def pack_vectors(vectors: ItemVectors) -> StoredVectors:
    """The vectors as the item's columns hold them: the item's embedding under the hash of its
    text and the template's version, and the functions' in their order under their texts."""
    embedding = function_embeddings = None
    if vectors.embedding is not None:
        assert vectors.text_hash is not None
        header = {"textHash": vectors.text_hash.hex(), "templateVersion": vectors.template_version}
        embedding = _pack(header, [vectors.embedding])
    if vectors.functions:
        header = {"functions": list(vectors.functions)}
        function_embeddings = _pack(header, list(vectors.functions.values()))
    return StoredVectors(embedding, function_embeddings)


def unpack_vectors(stored: StoredVectors) -> ItemVectors:
    """The vectors that `pack_vectors()` packed, of the columns that `stored` holds."""
    vectors = ItemVectors()
    if stored.embedding is not None:
        header, row = _unpack(stored.embedding)
        vectors.embedding = row
        vectors.text_hash = bytes.fromhex(header["textHash"])
        vectors.template_version = header["templateVersion"]
    if stored.function_embeddings is not None:
        header, rows = _unpack(stored.function_embeddings)
        texts = header["functions"]
        vectors.functions = dict(zip(texts, rows.reshape(len(texts), -1), strict=True))
    return vectors


async def note_texts(
    session: AsyncSession, account_id: uuid.UUID, item_ids: Sequence[uuid.UUID] | None
) -> dict[uuid.UUID, list[str]]:
    """The texts of the items' notes in their order, by item: of the items with `item_ids`, or
    of every item of the account for None."""
    query = (
        select(Note.item_id, Note.text)
        .where(Note.account_id == account_id, Note.item_id.is_not(None))
        .order_by(Note.item_id, Note.position)
    )
    if item_ids is not None:
        query = query.where(Note.item_id.in_(item_ids))
    texts: dict[uuid.UUID, list[str]] = {}
    for item_id, text in await session.execute(query):
        texts.setdefault(item_id, []).append(text)
    return texts


@dataclass
class ItemState:
    """An item as a writer of its vectors reads it: its text, its functions and its vectors of
    the writer's model."""

    id: uuid.UUID
    text: str
    functions: list[str]
    vectors: ItemVectors
    # Whether the row holds vectors of another model, which the next write replaces
    other_model: bool


async def read_states(
    session: AsyncSession,
    account_id: uuid.UUID,
    item_ids: Sequence[uuid.UUID] | None,
    model: str,
    *,
    lock: bool,
) -> list[ItemState]:
    """The items with `item_ids`, or every item of the account for None, in the order of their
    IDs, without those it no longer has. With `lock`, the transaction takes the write lock
    first and holds it until the commit, so that a save cannot change the item between a
    writer's comparison and its write."""
    if lock:
        await lock_database(session)
    query = (
        select(
            Item.id,
            Item.payload,
            Item.embedding,
            Item.function_embeddings,
            Item.embedding_model,
        )
        .where(Item.account_id == account_id)
        .order_by(Item.id)
    )
    if item_ids is not None:
        query = query.where(Item.id.in_(item_ids))
    rows = (await session.execute(query)).all()
    notes = await note_texts(session, account_id, item_ids)
    states = []
    for row in rows:
        content = load_content(row.payload)
        packed = StoredVectors(row.embedding, row.function_embeddings)
        stored = packed != StoredVectors()
        of_model = stored and row.embedding_model == model
        states.append(
            ItemState(
                row.id,
                render(content, notes.get(row.id, [])),
                [function.text for function in content.functions],
                unpack_vectors(packed) if of_model else ItemVectors(),
                stored and not of_model,
            )
        )
    return states


async def write_vectors(
    session: AsyncSession, account_id: uuid.UUID, state: ItemState, model: str
) -> None:
    """Write the state's vectors into the item's row as vectors of `model`. The caller holds the
    write lock, and commits."""
    packed = pack_vectors(state.vectors)
    await session.execute(
        update(Item)
        .where(Item.account_id == account_id, Item.id == state.id)
        .values(
            embedding=packed.embedding,
            function_embeddings=packed.function_embeddings,
            embedding_model=None if packed == StoredVectors() else model,
        )
        .execution_options(synchronize_session=False)
    )
    state.other_model = False


def _unit_rows(rows: Sequence[np.ndarray]) -> np.ndarray:
    """The rows as a matrix of 64-bit floats, each scaled to unit length, a zero row to NaN."""
    if not rows:
        return np.empty((0, 0))
    matrix = np.asarray(rows, dtype=np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        return matrix / np.linalg.norm(matrix, axis=1, keepdims=True)


def unit_vector(vector: Sequence[float] | np.ndarray) -> np.ndarray:
    """A query's vector, as the provider's 32-bit floats, scaled to unit length. A query is never
    kept, so it is compared at full precision."""
    return _unit_rows([np.asarray(vector, dtype=np.float32)])[0]


def distance_key(distance: float) -> float:
    """A cosine distance to sort by, with NaN, a zero vector's, after every other."""
    return math.inf if math.isnan(distance) else distance


@dataclass(frozen=True)
class AccountVectors:
    """An account's vectors of one model, as matrices whose rows have unit length."""

    # The items with an embedding, with their names, and the embeddings, a row each
    item_ids: list[uuid.UUID]
    names: list[str]
    embeddings: np.ndarray
    # The functions with an embedding: each one's item, text and place in the item's list, and
    # the embeddings, a row each
    function_item_ids: list[uuid.UUID]
    function_texts: list[str]
    function_positions: list[int]
    functions: np.ndarray
    # The row of each function, by its text, by item
    function_rows: dict[uuid.UUID, dict[str, int]]

    @classmethod
    def of(cls, items: Iterable[tuple[uuid.UUID, str, ItemVectors]]) -> "AccountVectors":
        item_ids: list[uuid.UUID] = []
        names: list[str] = []
        embeddings: list[np.ndarray] = []
        function_item_ids: list[uuid.UUID] = []
        texts: list[str] = []
        positions: list[int] = []
        functions: list[np.ndarray] = []
        function_rows: dict[uuid.UUID, dict[str, int]] = {}
        for item_id, name, vectors in items:
            if vectors.embedding is not None:
                item_ids.append(item_id)
                names.append(name)
                embeddings.append(vectors.embedding)
            for position, (text, vector) in enumerate(vectors.functions.items()):
                function_rows.setdefault(item_id, {})[text] = len(functions)
                function_item_ids.append(item_id)
                texts.append(text)
                positions.append(position)
                functions.append(vector)
        return cls(
            item_ids,
            names,
            _unit_rows(embeddings),
            function_item_ids,
            texts,
            positions,
            _unit_rows(functions),
            function_rows,
        )

    def embedding_distances(self, vector: Sequence[float] | np.ndarray) -> np.ndarray:
        """The cosine distance of each item's embedding to `vector`, in the order of `item_ids`."""
        if not self.item_ids:
            return np.empty(0)
        return 1 - np.clip(self.embeddings @ unit_vector(vector), -1, 1)


async def read_item_embeddings(
    session: AsyncSession, account_id: uuid.UUID, model: str
) -> AccountVectors:
    """The account's item embeddings of `model`, for the searches by the item: the catalog
    search, the duplicate check and the items near a Before you buy thing."""
    return await _read_account_vectors(session, account_id, model, "embedding")


async def read_function_embeddings(
    session: AsyncSession, account_id: uuid.UUID, model: str
) -> AccountVectors:
    """The account's function embeddings of `model`, for the search for replaceable things."""
    return await _read_account_vectors(session, account_id, model, "function_embeddings")


async def _read_account_vectors(
    session: AsyncSession, account_id: uuid.UUID, model: str, column: Column
) -> AccountVectors:
    """The account's vectors of `model` in `column`. The vectors of another model are stale, and
    the search misses their items until the backfill or a save embeds them again."""
    stored = getattr(Item, column)
    rows = await session.execute(
        select(Item.id, Item.payload, stored.label("stored"))
        .where(Item.account_id == account_id, Item.embedding_model == model, stored.is_not(None))
        .order_by(Item.id)
    )
    return AccountVectors.of(
        (
            row.id,
            # The name breaks the ties of the catalog search.
            load_content(row.payload).name,
            unpack_vectors(StoredVectors(**{column: row.stored})),
        )
        for row in rows
    )
