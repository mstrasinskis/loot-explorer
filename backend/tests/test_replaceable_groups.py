"""The groups of the search for replaceable things (app/decluttering/groups.py): the code forms
them from the judge's verdicts on pairs."""

import uuid

from app.decluttering.groups import Group, GroupItem, form_groups
from app.decluttering.judgment import Verdict
from app.search.replacements import Pair, PairMatch

A, B, C, D, E = (uuid.UUID(int=number) for number in range(1, 6))


def judged(
    first: uuid.UUID,
    second: uuid.UUID,
    similarity: float,
    *,
    goes: str = "both",
    job: str = "A job",
) -> tuple[Pair, Verdict]:
    """A judged pair: which of the two could go, `first`, `second`, `both` or `none`."""
    pair = Pair(first, second, (PairMatch("does", "does too", similarity),))
    verdict = Verdict(
        job=job,
        first_only=f"only {first.int}",
        second_only=f"only {second.int}",
        first_can_go=goes in ("first", "both"),
        second_can_go=goes in ("second", "both"),
    )
    return pair, verdict


def ids(groups: list[Group]) -> list[list[uuid.UUID]]:
    return [[item.item_id for item in group.items] for group in groups]


def test_a_pair_of_which_an_item_could_go_is_a_group() -> None:
    groups = form_groups([judged(A, B, 0.9, goes="second", job="Heating water")])

    assert groups == [
        Group("Heating water", (GroupItem(A, "only 1", False), GroupItem(B, "only 2", True)))
    ]


def test_a_pair_of_which_neither_could_go_is_no_group() -> None:
    assert form_groups([judged(A, B, 0.99, goes="none")]) == []


def test_items_of_which_every_two_are_linked_are_one_group() -> None:
    groups = form_groups(
        [judged(A, B, 0.8), judged(B, C, 0.9, job="The nearest"), judged(A, C, 0.85)]
    )

    # The nearest pair starts the group and names its job, and the third item joins it.
    assert ids(groups) == [[B, C, A]]
    assert groups[0].job == "The nearest"
    assert all(item.can_go for item in groups[0].items)
    # What only an item does is from its nearest pair in the group: A's is with C.
    assert [item.only for item in groups[0].items] == ["only 2", "only 3", "only 1"]


def test_a_chain_is_not_a_group() -> None:
    # A replaces B and B replaces C, and nothing says that A and C replace each other.
    groups = form_groups([judged(A, B, 0.9), judged(B, C, 0.8)])

    assert ids(groups) == [[A, B]]


def test_a_pair_judged_apart_keeps_a_third_item_out() -> None:
    groups = form_groups([judged(A, B, 0.9), judged(B, C, 0.8), judged(A, C, 0.95, goes="none")])

    assert ids(groups) == [[A, B]]


def test_two_groups_become_one_when_every_two_of_their_items_are_linked() -> None:
    pairs = [
        judged(A, B, 0.95),
        judged(C, D, 0.9),
        judged(A, C, 0.85),
        judged(A, D, 0.85),
        judged(B, C, 0.85),
        judged(B, D, 0.8),
    ]

    assert ids(form_groups(pairs)) == [[A, B, C, D]]
    # Without the last link the two groups stay apart.
    assert ids(form_groups(pairs[:-1])) == [[A, B], [C, D]]


def test_the_groups_come_in_the_order_of_their_nearest_pairs() -> None:
    groups = form_groups([judged(A, B, 0.8), judged(C, D, 0.9), judged(B, E, 0.7, goes="none")])

    assert ids(groups) == [[C, D], [A, B]]


def test_a_loved_item_never_goes_and_still_replaces_another() -> None:
    both = [judged(A, B, 0.9)]

    assert form_groups(both, loved={A}) == [
        Group("A job", (GroupItem(A, "only 1", False), GroupItem(B, "only 2", True)))
    ]
    # A pair of which only the loved item could go is no group.
    assert form_groups([judged(A, B, 0.9, goes="first")], loved={A}) == []
    assert form_groups(both, loved={A, B}) == []


def test_an_item_could_go_when_any_pair_of_its_group_says_so() -> None:
    groups = form_groups(
        [
            judged(A, B, 0.9, goes="second"),
            judged(A, C, 0.8, goes="first"),
            judged(B, C, 0.7, goes="second"),
        ]
    )

    assert [(item.item_id, item.can_go) for item in groups[0].items] == [
        (A, True),
        (B, True),
        (C, True),
    ]
