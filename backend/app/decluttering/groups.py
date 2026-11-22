"""The groups of the search for replaceable things (docs/adr/0036-decluttering-in-the-chat.md):
sets of items of which every two could replace each other, built by the code from the judge's
verdicts on pairs, so that no model decides which items stand together."""

import uuid
from collections.abc import Collection, Iterable
from dataclasses import dataclass

from app.decluttering.judgment import Verdict
from app.search.replacements import Pair


@dataclass(frozen=True)
class GroupItem:
    """An item of a group: what only it does, by the verdict of its nearest pair in the group,
    and whether it could go because another item of the group does its job."""

    item_id: uuid.UUID
    only: str
    can_go: bool


@dataclass(frozen=True)
class Group:
    """Items that do one job in the person's life, the nearest pair first, with the job as the
    verdict of that pair names it. At least one of them could go."""

    job: str
    items: tuple[GroupItem, ...]


@dataclass(frozen=True)
class _Link:
    """A judged pair of which an item could go."""

    pair: Pair
    verdict: Verdict
    first_goes: bool
    second_goes: bool

    def holds(self, item_id: uuid.UUID) -> bool:
        return item_id in (self.pair.first, self.pair.second)


def _links(judged: Iterable[tuple[Pair, Verdict]], loved: Collection[uuid.UUID]) -> list[_Link]:
    """The pairs of which an item could go, the nearest first. A loved item never goes, and
    still stands as what replaces the other."""
    links = []
    for pair, verdict in judged:
        first_goes = verdict.first_can_go and pair.first not in loved
        second_goes = verdict.second_can_go and pair.second not in loved
        if first_goes or second_goes:
            links.append(_Link(pair, verdict, first_goes, second_goes))
    return sorted(
        links, key=lambda link: (-link.pair.similarity, link.pair.first, link.pair.second)
    )


def form_groups(
    judged: Iterable[tuple[Pair, Verdict]], loved: Collection[uuid.UUID] = ()
) -> list[Group]:
    """The groups of the judged pairs, the group of the nearest pair first.

    A pair of which an item could go is a link. The links are taken the nearest first: a link
    between two items without a group starts one, and an item joins a group, or two groups
    become one, only when every two of the items are linked. So an item stands in one group at
    most, and a chain of look-alikes, of which the ends replace nothing of each other, does not
    become a group.
    """
    links = _links(judged, loved)
    linked = {frozenset((link.pair.first, link.pair.second)) for link in links}
    group_of: dict[uuid.UUID, int] = {}
    members: dict[int, list[uuid.UUID]] = {}
    for number, link in enumerate(links):
        first, second = link.pair.first, link.pair.second
        first_group, second_group = group_of.get(first), group_of.get(second)
        if first_group is None and second_group is None:
            members[number] = [first, second]
            group_of[first] = group_of[second] = number
            continue
        if first_group == second_group:
            continue
        # The items to bring together: a group and an item, or two groups
        kept = members[first_group] if first_group is not None else [first]
        joining = members[second_group] if second_group is not None else [second]
        if not all(frozenset((one, other)) in linked for one in kept for other in joining):
            continue
        target = first_group if first_group is not None else second_group
        assert target is not None
        if first_group is not None and second_group is not None:
            del members[second_group]
        members[target] = [*kept, *joining] if target == first_group else [*joining, *kept]
        for item_id in members[target]:
            group_of[item_id] = target
    # A group's number is the place of the link that started it, so the order is the nearest's.
    return [_group(members[number], links) for number in sorted(members)]


def _group(item_ids: list[uuid.UUID], links: list[_Link]) -> Group:
    inside = [
        link for link in links if link.pair.first in item_ids and link.pair.second in item_ids
    ]
    items = []
    for item_id in item_ids:
        own = [link for link in inside if link.holds(item_id)]
        nearest = own[0]
        is_first = nearest.pair.first == item_id
        items.append(
            GroupItem(
                item_id=item_id,
                only=nearest.verdict.first_only if is_first else nearest.verdict.second_only,
                can_go=any(
                    link.first_goes if link.pair.first == item_id else link.second_goes
                    for link in own
                ),
            )
        )
    return Group(job=inside[0].verdict.job, items=tuple(items))
