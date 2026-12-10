"""How a save replaces the functions of an item, and how the refresh writes them: the identity
rule, the order, what a kept function keeps, and the refresh's hash."""

from app.catalog.content import StoredFunction
from app.catalog.fields import FunctionSource
from app.catalog.functions import merge_functions
from app.catalog.schemas import FunctionInput

NOW = 1_792_000_000_000
LATER = NOW + 3_600_000
HASH = bytes(range(32))


def function(text: str, source: FunctionSource = "recognition") -> FunctionInput:
    return FunctionInput(text=text, source=source)


def test_a_repeated_function_keeps_its_source_and_time_and_the_others_are_written_anew() -> None:
    stored = merge_functions([], [function("carries groceries"), function("holds a laptop")], NOW)

    # The laptop function comes first now and claims another source, the groceries one is
    # edited, and one function is new.
    merged = merge_functions(
        stored,
        [
            function("holds a laptop", "user"),
            function("carries groceries home", "user"),
            function("hangs on a hook", "refresh"),
        ],
        LATER,
    )

    assert merged == [
        StoredFunction("holds a laptop", "recognition", NOW),
        StoredFunction("carries groceries home", "user", LATER),
        StoredFunction("hangs on a hook", "refresh", LATER),
    ]


def test_the_merge_leaves_the_stored_functions_as_they_are() -> None:
    stored = [StoredFunction("boils water", "recognition", NOW)]

    merge_functions(stored, [function("boils water")], LATER, source_hash=HASH)

    assert stored == [StoredFunction("boils water", "recognition", NOW)]


def test_the_refresh_stamps_its_hash_on_every_function_but_the_persons() -> None:
    stored = merge_functions(
        [], [function("boils water"), function("keeps water hot", "user")], NOW
    )

    # The refresh keeps what the recognition wrote and what the person wrote, and adds one.
    merged = merge_functions(
        stored,
        [
            function("boils water", "refresh"),
            function("whistles", "refresh"),
            function("keeps water hot", "user"),
        ],
        LATER,
        source_hash=HASH,
    )

    assert [(f.text, f.source, f.created_at, f.source_hash) for f in merged] == [
        ("boils water", "recognition", NOW, HASH),
        ("whistles", "refresh", LATER, HASH),
        ("keeps water hot", "user", NOW, None),
    ]


def test_a_save_without_a_hash_leaves_the_kept_hashes_as_they_are() -> None:
    stored = merge_functions([], [function("boils water", "refresh")], NOW, source_hash=HASH)

    merged = merge_functions(
        stored, [function("boils water", "user"), function("whistles", "user")], LATER
    )

    assert [(f.text, f.source, f.source_hash) for f in merged] == [
        ("boils water", "refresh", HASH),
        ("whistles", "user", None),
    ]
