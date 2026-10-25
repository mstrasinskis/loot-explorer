"""The functions of an item: how a save replaces their list, and how the refresh of the functions
writes what the model read from the item's text while keeping what the person wrote. They live
in the item's payload (app/catalog/content.py)."""

from collections.abc import Sequence
from dataclasses import replace

from app.catalog.content import StoredFunction
from app.catalog.schemas import FunctionInput


def merge_functions(
    stored: Sequence[StoredFunction],
    functions: Sequence[FunctionInput],
    now: int,
    *,
    source_hash: bytes | None = None,
) -> list[StoredFunction]:
    """The item's functions as the given list, in its order.

    A function whose text the item has already keeps its source and its creation time, and its
    embedding in the item's vectors, so an edited text is a new function, written `now`, in Unix
    milliseconds, without an embedding, with the source that the caller gives it. The caller
    drops the embeddings of the functions that the list lacks (app/search/vectors.py). With
    `source_hash`, the refresh's, every function that is not the person's gets it, the kept ones
    too, so that the next refresh sees the item's functions as current.
    """
    by_text = {function.text: function for function in stored}
    merged = []
    for function in functions:
        kept = by_text.get(function.text)
        written = (
            StoredFunction(function.text, function.source, now) if kept is None else replace(kept)
        )
        if source_hash is not None and written.source != "user":
            written.source_hash = source_hash
        merged.append(written)
    return merged
