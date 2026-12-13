"""The system prompt of a Before you buy session: the thing, the items near it with their use, age,
price and cost per use, the notes about the person, and the date."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from langchain_openrouter import ChatOpenRouter

from app.before_you_buy.agent import build_before_you_buy_model
from app.before_you_buy.prompt import (
    BEFORE_YOU_BUY_TUNINGS,
    RULES,
    UNKNOWN_PURCHASE_DATE,
    OwnedItem,
    age_phrase,
    build_session_prompt,
    cost_per_use,
)
from app.before_you_buy.thing import BeforeYouBuyThing
from app.catalog.handles import handle
from app.config import Settings
from app.decluttering.rendering import CatalogNote
from app.llm.chat import ChatModel
from app.llm.tuning import Tuning
from app.schemas import unix_ms
from tests.helpers import CHAT_MODEL

NOW = datetime(2026, 10, 13, 12, tzinfo=UTC)
THING = BeforeYouBuyThing(
    name="Black rain jacket",
    notes=["A light waterproof jacket.", "Packs into its own pocket."],
    functions=["keeps rain off", "packs small"],
    category="clothing",
    colors=["black"],
    purchase_price=89,
)


def owned(number: int, name: str, **fields: Any) -> OwnedItem:
    values: dict[str, Any] = {
        "id": uuid.uuid4(),
        "number": number,
        "name": name,
        "category": "clothing",
        "colors": ("navy",),
        "days_between_uses": 7,
        "purchase_price": 52,
        "annual_upkeep": 0,
        "purchase_date": unix_ms(NOW - timedelta(days=91)),
        "notes": (),
    }
    return OwnedItem(**(values | fields))


def test_the_prompt_lists_the_thing_the_items_near_it_and_the_person() -> None:
    shell = owned(
        1, "Navy shell jacket", notes=("Waterproof, with a hood.",), functions=("keeps rain off",)
    )
    parka = owned(
        2,
        "Green parka",
        colors=("green", "black"),
        days_between_uses=30.44,
        purchase_price=180,
        annual_upkeep=10,
        purchase_date=unix_ms(NOW - timedelta(days=800)),
    )
    notes = [
        CatalogNote("Cycles to work every day."),
        CatalogNote("Wears it on rainy rides.", shell.id),
    ]

    prompt = build_session_prompt(CHAT_MODEL, THING, [shell, parka], notes, NOW)

    assert prompt.startswith(RULES)
    assert (
        "# The thing\n\n**Black rain jacket**\n\n- Category: clothing\n- Colors: black\n"
        "- Price: $89\n- Functions: keeps rain off; packs small\n- A light waterproof jacket.\n"
        "- Packs into its own pocket.\n" in prompt
    )
    assert (
        f"# What they own like it\n\n- ID {handle(1)}: Navy shell jacket (clothing; navy; used "
        "weekly; bought 3 months ago for $52, upkeep $0 a year; about $1.00 per use so far)\n"
        "  Functions: keeps rain off\n"
        "  - Waterproof, with a hood.\n"
        f"- ID {handle(2)}: Green parka (clothing; green, black; used monthly; bought 2 years ago "
        "for $180, upkeep $10 a year; about $7.68 per use so far)\n" in prompt
    )
    assert (
        "# About the person\n\n- Cycles to work every day.\n"
        f"- Wears it on rainy rides. (about ID {handle(1)}, Navy shell jacket)\n" in prompt
    )
    assert prompt.endswith("\n\nToday is 2026-10-13.\n")


def test_an_item_of_several_things_says_how_many_and_that_its_figures_are_each_ones() -> None:
    socks = owned(1, "Navy wool socks", quantity=6, purchase_price=12, annual_upkeep=1)

    prompt = build_session_prompt(CHAT_MODEL, THING, [socks], [], NOW)

    assert (
        f"- ID {handle(1)}: Navy wool socks (clothing; navy; 6 of them, each used weekly; bought "
        "3 months ago for $12 each, upkeep $1 a year each; about $0.25 per use so far)\n" in prompt
    )


def test_a_thing_without_price_or_colors_and_nothing_near_it() -> None:
    thing = THING.model_copy(
        update={"colors": [], "purchase_price": None, "notes": [], "functions": []}
    )

    prompt = build_session_prompt(CHAT_MODEL, thing, [], [], NOW)

    assert "**Black rain jacket**\n\n- Category: clothing\n- Price: unknown\n\n" in prompt
    assert "# What they own like it\n\nNothing: their catalog holds no item near it.\n" in prompt
    assert "# About the person\n\nNothing is known about the person.\n" in prompt


@pytest.mark.anyio
async def test_a_model_with_a_tuning_of_its_own_gets_its_rules_and_its_effort(
    make_settings: Callable[..., Settings], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(
        BEFORE_YOU_BUY_TUNINGS,
        "another/model",
        Tuning(prompt="Other rules.\n", reasoning_effort="high"),
    )

    def effort(model: ChatModel) -> object:
        assert isinstance(model.llm, ChatOpenRouter)
        return model.llm.reasoning

    async with httpx.AsyncClient() as client:
        own = build_before_you_buy_model(client, make_settings(), "another/model")
        of_the_default = build_before_you_buy_model(client, make_settings(), "a-third/model")

    assert build_session_prompt("another/model", THING, [], [], NOW).startswith(
        "Other rules.\n\n# The thing\n"
    )
    assert effort(own) == {"effort": "high"}
    # A model without a tuning runs on the default model's rules, at its own effort.
    assert build_session_prompt("a-third/model", THING, [], [], NOW).startswith(RULES)
    assert effort(of_the_default) is None


def test_cost_per_use_counts_a_year_at_least_and_needs_a_use_and_a_date() -> None:
    weekly = owned(1, "Shell")

    # A year at least: 52 dollars over a year of weekly uses
    assert round(cost_per_use(weekly, NOW) or 0, 4) == round(52 / (365.25 / 7), 4)
    # Two years: the price and two years of upkeep over two years of monthly uses
    two_years = owned(
        2,
        "Parka",
        days_between_uses=30.44,
        purchase_price=180,
        annual_upkeep=10,
        purchase_date=unix_ms(NOW - timedelta(days=730.5)),
    )
    assert round(cost_per_use(two_years, NOW) or 0, 4) == round(200 / (365.25 / 30.44 * 2), 4)
    assert cost_per_use(owned(3, "Never", days_between_uses=0), NOW) is None
    assert cost_per_use(owned(4, "Unknown", purchase_date=UNKNOWN_PURCHASE_DATE), NOW) is None
    # Without a use in its time, it counts one use.
    yearly = owned(5, "Rare", days_between_uses=487, purchase_price=30)
    assert cost_per_use(yearly, NOW) == 30


def test_the_age_in_words() -> None:
    def ago(days: float) -> str:
        return age_phrase(unix_ms(NOW - timedelta(days=days)), NOW)

    assert age_phrase(UNKNOWN_PURCHASE_DATE, NOW) == "bought on an unknown date"
    assert ago(10) == "bought less than a month ago"
    assert ago(30) == "bought 1 month ago"
    assert ago(200) == "bought 7 months ago"
    assert ago(700) == "bought 23 months ago"
    assert ago(1000) == "bought 3 years ago"
