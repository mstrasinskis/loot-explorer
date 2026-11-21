"""Helpers for the tests of the search for replaceable things
(docs/adr/0036-decluttering-in-the-chat.md): the vectors of the functions by their texts, an item
saved with its functions, and a judge on OpenRouter's mocked route, which answers each pair by
the names of its two items."""

import json
import re
import uuid
from collections.abc import Callable
from functools import partial
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncConnection

from app.config import Settings
from app.decluttering.search import Found, find_replaceable
from tests.conftest import db_session
from tests.helpers import EMBEDDING_MODEL, chat_completion, direction, embeddings_body, vector
from tests.items import ITEM, function, new_id, put_item
from tests.vectors import keyed_account

# Unit vectors, so that the cosine similarity of two of them is their dot product. Three jobs,
# each on an axis of its own: "heats water on a hob" lies 0.9 from "boils water" and "keeps water
# hot" 0.8, and the two lie 0.72 from each other, under the default threshold; "grills
# sandwiches" lies 0.9 from "toasts bread", and "carries a laptop" 0.8 from "carries groceries".
VECTORS: dict[str, list[float]] = {
    "boils water": direction(1),
    "heats water on a hob": direction(0.9, 0, 0, 0.43589),
    "keeps water hot": direction(0.8, 0, 0, 0, 0.6),
    "toasts bread": direction(0, 1),
    "grills sandwiches": direction(0, 0.9, 0, 0, 0, 0.43589),
    "carries groceries": direction(0, 0, 1),
    "carries a laptop": direction(0, 0, 0.8, 0, 0, 0, 0.6),
}

Decide = Callable[[str, str], dict[str, Any] | None]

_PAIR_LINE = re.compile(
    r"^(\d+)\. First ID \w+, (.+?); second ID \w+, (.+?)\. Near: ", re.MULTILINE
)


def embed_by_text(request: httpx.Request) -> httpx.Response:
    """Answer an embeddings request with the vector of each text, and a default for an item's."""
    texts = json.loads(request.content)["input"]
    return httpx.Response(
        200, json=embeddings_body(*(VECTORS.get(text, vector(1)) for text in texts))
    )


async def save(
    api: httpx.AsyncClient, token: str, name: str, *functions: str, **fields: Any
) -> uuid.UUID:
    """Save an item with `functions`, and `fields` beside them."""
    item_id = new_id()
    item = ITEM | {"name": name, "functions": [function(text) for text in functions]} | fields
    assert (await put_item(api, token, item_id, item)).status_code == 201
    return uuid.UUID(item_id)


async def save_kitchen(api: httpx.AsyncClient, token: str) -> dict[str, uuid.UUID]:
    """Seven things with four near pairs: the kettle with the stovetop kettle and with the
    thermos, the toaster with the grill, and the tote with the backpack. By their names."""
    things = {
        "Electric kettle": "boils water",
        "Stovetop kettle": "heats water on a hob",
        "Thermos": "keeps water hot",
        "Toaster": "toasts bread",
        "Sandwich grill": "grills sandwiches",
        "Canvas tote": "carries groceries",
        "Backpack": "carries a laptop",
    }
    return {name: await save(api, token, name, text) for name, text in things.items()}


def verdict(
    job: str = "Heating water",
    *,
    first: bool = False,
    second: bool = False,
    first_only: str = "",
    second_only: str = "",
) -> dict[str, Any]:
    """A verdict as the judge writes it, without its pair's number: whether the first could go,
    and the second."""
    return {
        "job": job,
        "first_only": first_only,
        "second_only": second_only,
        "first_can_go": first,
        "second_can_go": second,
    }


def pairs_of(request: httpx.Request) -> list[tuple[int, str, str]]:
    """The pairs of a call of the judge: each one's number and the names of its two items."""
    content = json.loads(request.content)["messages"][1]["content"]
    return [(int(number), first, second) for number, first, second in _PAIR_LINE.findall(content)]


def names_of(request: httpx.Request) -> list[frozenset[str]]:
    """The pairs of a call of the judge, each as its two names."""
    return [frozenset((first, second)) for _, first, second in pairs_of(request)]


def answer_with(request: httpx.Request, decide: Decide) -> httpx.Response:
    """The judge's answer to a call: `decide`'s verdict of each pair, by the names of its first
    and second item, and none for a pair that it answers with None."""
    verdicts = [
        {"pair": number, **decided}
        for number, first, second in pairs_of(request)
        if (decided := decide(first, second)) is not None
    ]
    return httpx.Response(200, json=chat_completion(json.dumps({"verdicts": verdicts})))


def judge_with(decide: Decide) -> Callable[[httpx.Request], httpx.Response]:
    """A side effect for the judge's route that answers with `decide`'s verdicts."""
    return partial(answer_with, decide=decide)


def goes(*names: str) -> Decide:
    """A judge by which the items of `names` could go, whatever their pair, and no other."""

    def decide(first: str, second: str) -> dict[str, Any]:
        return verdict(
            first=first in names,
            second=second in names,
            first_only=f"Only the {first.lower()}",
            second_only=f"Only the {second.lower()}",
        )

    return decide


async def search(
    db_connection: AsyncConnection, token: str, settings: Settings, **options: Any
) -> Found:
    """Search the catalog of the sign-in's account as the assistant's tool does."""
    account = await keyed_account(db_connection, token)
    async with httpx.AsyncClient() as client:
        return await find_replaceable(
            partial(db_session, db_connection),
            account.key,
            account.id,
            client,
            settings,
            EMBEDDING_MODEL,
            **options,
        )


def named(found: Found) -> list[dict[str, bool]]:
    """The groups that a search found, each as its items' names with whether each could go, in
    the order of the groups' first names."""
    groups = [
        {found.items[item.item_id].name: item.can_go for item in group.items}
        for group in found.groups
    ]
    return sorted(groups, key=lambda group: min(group))
