"""The vectors of an item, sealed in its row (ADR-0028): the item's embedding, made from its text,
for the catalog search and the duplicate check, and the embedding of each function, by which the
items that share a function are found (ADR-0022). `items.embedding_model` names the model that
made them, so that the vectors of another model show as stale without opening the row.

Every writer locks the item's row and fits its vectors to the item as it is then, so that a vector
never belongs to a text that the item no longer has. The searches read an account's vectors of one
model at once, open them, and compare them as matrices.
"""

import json
import math
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

import numpy as np
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.crypto import Key, place, seal, unseal
from app.models import Item, ItemFunction, Note
from app.search.template import TEMPLATE_VERSION, render, text_hash

# As the provider's vectors arrive and as pgvector stored them: 32-bit floats
_FLOAT = np.dtype("<f4")


@dataclass
class ItemVectors:
    """An item's vectors, opened."""

    # The item's embedding, with the hash of the text it was made from and the template's version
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
        self.embedding = np.asarray(vector, dtype=_FLOAT)
        self.text_hash, self.template_version = text_hash(text), TEMPLATE_VERSION

    def set_function(self, text: str, vector: Sequence[float]) -> None:
        self.functions[text] = np.asarray(vector, dtype=_FLOAT)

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


def _vectors_place(item_id: uuid.UUID) -> bytes:
    return place("items", "vectors", item_id)


def seal_vectors(key: Key, item_id: uuid.UUID, vectors: ItemVectors) -> bytes | None:
    """The vectors as `items.vectors` holds them, or None when there are none.

    The plaintext is the length of a JSON header as four bytes, the header, which names the
    rows, and the rows as little-endian 32-bit floats: the item's embedding first, if any, then
    the functions' in their order.
    """
    rows = [
        *([] if vectors.embedding is None else [vectors.embedding]),
        *vectors.functions.values(),
    ]
    if not rows:
        return None
    item = None
    if vectors.embedding is not None:
        assert vectors.text_hash is not None
        item = {"textHash": vectors.text_hash.hex(), "templateVersion": vectors.template_version}
    header = json.dumps(
        {"item": item, "functions": list(vectors.functions)}, separators=(",", ":")
    ).encode()
    body = np.asarray(rows, dtype=_FLOAT).tobytes()
    plaintext = len(header).to_bytes(4, "big") + header + body
    return seal(key, plaintext, _vectors_place(item_id))


def open_vectors(key: Key, item_id: uuid.UUID, sealed: bytes | None) -> ItemVectors:
    """The vectors that `seal_vectors()` sealed. Raises SealError."""
    if sealed is None:
        return ItemVectors()
    plaintext = unseal(key, sealed, _vectors_place(item_id))
    size = int.from_bytes(plaintext[:4], "big")
    header = json.loads(plaintext[4 : 4 + size])
    item, texts = header["item"], header["functions"]
    count = (item is not None) + len(texts)
    rows = np.frombuffer(plaintext[4 + size :], dtype=_FLOAT).reshape(count, -1)
    vectors = ItemVectors(functions=dict(zip(texts, rows[count - len(texts) :], strict=True)))
    if item is not None:
        vectors.embedding = rows[0]
        vectors.text_hash = bytes.fromhex(item["textHash"])
        vectors.template_version = item["templateVersion"]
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


async def function_texts(
    session: AsyncSession, account_id: uuid.UUID, item_ids: Sequence[uuid.UUID] | None
) -> dict[uuid.UUID, list[str]]:
    """The texts of the items' functions in their order, by item, as `note_texts()` reads the
    notes'."""
    query = (
        select(ItemFunction.item_id, ItemFunction.text)
        .where(ItemFunction.account_id == account_id)
        .order_by(ItemFunction.item_id, ItemFunction.position)
    )
    if item_ids is not None:
        query = query.where(ItemFunction.item_id.in_(item_ids))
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
    key: Key,
    account_id: uuid.UUID,
    item_ids: Sequence[uuid.UUID] | None,
    model: str,
    *,
    lock: bool,
) -> list[ItemState]:
    """The items with `item_ids`, or every item of the account for None, in the order of their
    IDs, without those it no longer has. With `lock`, the rows stay locked until the commit, and
    the notes and the functions are read after the lock, so that a save cannot change them
    between a writer's comparison and its write."""
    query = (
        select(Item.id, Item.name, Item.category, Item.colors, Item.vectors, Item.embedding_model)
        .where(Item.account_id == account_id)
        .order_by(Item.id)
    )
    if item_ids is not None:
        query = query.where(Item.id.in_(item_ids))
    if lock:
        query = query.with_for_update()
    rows = (await session.execute(query)).all()
    notes = await note_texts(session, account_id, item_ids)
    functions = await function_texts(session, account_id, item_ids)
    states = []
    for row in rows:
        of_model = row.vectors is not None and row.embedding_model == model
        states.append(
            ItemState(
                row.id,
                render(row, notes.get(row.id, [])),
                functions.get(row.id, []),
                open_vectors(key, row.id, row.vectors) if of_model else ItemVectors(),
                row.vectors is not None and not of_model,
            )
        )
    return states


async def write_vectors(
    session: AsyncSession, key: Key, account_id: uuid.UUID, state: ItemState, model: str
) -> None:
    """Seal the state's vectors into the item's row as vectors of `model`. The caller holds the
    row's lock, and commits."""
    sealed = seal_vectors(key, state.id, state.vectors)
    await session.execute(
        update(Item)
        .where(Item.account_id == account_id, Item.id == state.id)
        .values(vectors=sealed, embedding_model=None if sealed is None else model)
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


def unit_vector(vector: Sequence[float]) -> np.ndarray:
    """A query's vector as the rows are stored, in 32-bit floats, then scaled to unit length."""
    return _unit_rows([np.asarray(vector, dtype=_FLOAT)])[0]


def distance_key(distance: float) -> float:
    """A cosine distance to sort by, with NaN, a zero vector's, after every other."""
    return math.inf if math.isnan(distance) else distance


@dataclass(frozen=True)
class AccountVectors:
    """An account's vectors of one model, opened, as matrices whose rows have unit length."""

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

    def embedding_distances(self, vector: Sequence[float]) -> np.ndarray:
        """The cosine distance of each item's embedding to `vector`, in the order of `item_ids`."""
        if not self.item_ids:
            return np.empty(0)
        return 1 - np.clip(self.embeddings @ unit_vector(vector), -1, 1)


async def read_account_vectors(
    session: AsyncSession, key: Key, account_id: uuid.UUID, model: str
) -> AccountVectors:
    """The account's vectors of `model`, opened, for a search. The vectors of another model are
    stale, and the search misses their items until the backfill or a save embeds them again."""
    rows = await session.execute(
        select(Item.id, Item.name, Item.vectors)
        .where(
            Item.account_id == account_id,
            Item.embedding_model == model,
            Item.vectors.is_not(None),
        )
        .order_by(Item.id)
    )
    return AccountVectors.of(
        (row.id, row.name, open_vectors(key, row.id, row.vectors)) for row in rows
    )
