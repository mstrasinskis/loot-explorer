"""The judge of the search for replaceable things (app/decluttering/judgment.py): what it reads
of a batch of pairs, the verdicts it places, the hash that keeps a verdict, and its call to a
mocked OpenRouter."""

import json
import uuid
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import httpx
import pytest
import respx

from app.catalog.handles import handle
from app.config import Settings
from app.decluttering.judgment import (
    JUDGE_TUNINGS,
    JUDGMENT_OUTPUT_SCHEMA,
    JUDGMENT_PROMPT,
    MAX_JOB_LENGTH,
    MAX_ONLY_LENGTH,
    Catalog,
    JudgeTuning,
    Verdict,
    build_judgment_input,
    input_hash,
    judge,
    parse_verdicts,
)
from app.decluttering.rendering import CatalogItem, CatalogNote
from app.errors import ApiError
from app.search.replacements import Pair, PairMatch
from tests.helpers import CHAT_MODEL, OPENROUTER_URL, USAGE, chat_completion
from tests.replaceable import verdict

pytestmark = pytest.mark.anyio


def thing(number: int, name: str, *functions: str, **fields: Any) -> CatalogItem:
    values: dict[str, Any] = {
        "id": uuid.UUID(int=number),
        "number": number,
        "name": name,
        "category": "kitchen",
        "colors": ("white",),
        "stored_in": None,
        "is_container": False,
        "days_between_uses": 7,
        "purchase_price": 30,
        "annual_upkeep": 0,
        "notes": (),
        "functions": functions,
    }
    return CatalogItem(**(values | fields))


def pair_of(first: CatalogItem, second: CatalogItem, similarity: float = 0.9) -> Pair:
    """The pair of two items, found by the first function of each."""
    return Pair(
        first.id, second.id, (PairMatch(first.functions[0], second.functions[0], similarity),)
    )


KETTLE = thing(
    1, "Electric kettle", "boils water", notes=(CatalogNote("A gift", uuid.UUID(int=2)),)
)
STOVETOP = thing(2, "Stovetop kettle", "heats water on a hob", days_between_uses=30.44)
THERMOS = thing(3, "Thermos", "keeps water hot")
CATALOG = Catalog.of([KETTLE, STOVETOP, THERMOS], [CatalogNote("I drink tea all day")])
PAIRS = [pair_of(KETTLE, STOVETOP), pair_of(KETTLE, THERMOS, 0.8)]


def test_the_input_holds_the_person_each_item_once_and_the_pairs_by_number() -> None:
    assert build_judgment_input(PAIRS, CATALOG) == (
        "# About the person\n"
        "\n"
        "- I drink tea all day\n"
        "\n"
        "# The things\n"
        "\n"
        f"- ID {handle(1)}: Electric kettle (kitchen; white; used weekly; "
        "bought for $30, upkeep $0 a year)\n"
        "  Functions: boils water\n"
        f"  - A gift (about ID {handle(2)}, Stovetop kettle)\n"
        f"- ID {handle(2)}: Stovetop kettle (kitchen; white; used monthly; "
        "bought for $30, upkeep $0 a year)\n"
        "  Functions: heats water on a hob\n"
        f"- ID {handle(3)}: Thermos (kitchen; white; used weekly; "
        "bought for $30, upkeep $0 a year)\n"
        "  Functions: keeps water hot\n"
        "\n"
        "# The pairs\n"
        "\n"
        f"1. First ID {handle(1)}, Electric kettle; second ID {handle(2)}, Stovetop kettle. "
        "Near: boils water ≈ heats water on a hob\n"
        f"2. First ID {handle(1)}, Electric kettle; second ID {handle(3)}, Thermos. "
        "Near: boils water ≈ keeps water hot\n"
    )


def test_the_input_names_no_uuid_and_no_mark() -> None:
    loved = replace(KETTLE, mark="loved")
    catalog = Catalog.of([loved, STOVETOP, THERMOS], [])

    text = build_judgment_input(PAIRS, catalog)

    assert "Nothing is known about the person." in text
    assert "loved" not in text
    for item in (KETTLE, STOVETOP, THERMOS):
        assert str(item.id) not in text


def test_the_verdicts_are_placed_by_their_numbers_cleaned_and_clipped() -> None:
    output = {
        "verdicts": [
            {"pair": 2} | verdict("  Hot water\nfor tea  ", second=True, first_only="x" * 200),
            {"pair": 1} | verdict("j" * 200, first=True),
        ]
    }

    verdicts, dropped = parse_verdicts(output, PAIRS)

    assert dropped == 0
    assert verdicts == {
        (KETTLE.id, STOVETOP.id): Verdict("j" * MAX_JOB_LENGTH, "", "", True, False),
        (KETTLE.id, THERMOS.id): Verdict(
            "Hot water for tea", "x" * MAX_ONLY_LENGTH, "", False, True
        ),
    }


def test_a_verdict_of_no_pair_or_a_second_one_is_dropped_and_a_missing_one_stays_unjudged() -> None:
    output = {
        "verdicts": [
            {"pair": 1} | verdict(first=True),
            {"pair": 1} | verdict(second=True),
            {"pair": 0} | verdict(),
            {"pair": 3} | verdict(),
        ]
    }

    verdicts, dropped = parse_verdicts(output, PAIRS)

    assert dropped == 3
    assert verdicts == {(KETTLE.id, STOVETOP.id): Verdict("Heating water", "", "", True, False)}


def test_a_verdict_without_a_job_takes_the_function_that_found_the_pair() -> None:
    verdicts, _ = parse_verdicts({"verdicts": [{"pair": 1} | verdict("  ")]}, PAIRS)

    assert verdicts[KETTLE.id, STOVETOP.id].job == "boils water"


@pytest.mark.parametrize(
    "output",
    [
        [],
        {"verdicts": "none"},
        {"verdicts": [{"pair": 1}]},
        {"verdicts": [{"pair": "one"} | verdict()]},
        {"verdicts": [{"pair": 1} | verdict() | {"first_can_go": "perhaps"}]},
    ],
)
def test_an_answer_of_another_shape_is_refused(output: object) -> None:
    with pytest.raises(ValueError):
        parse_verdicts(output, PAIRS)


def test_the_hash_follows_what_the_judge_reads_of_the_two_items() -> None:
    pair = PAIRS[0]
    first = input_hash(pair, CATALOG, CHAT_MODEL)

    def with_kettle(**fields: Any) -> str:
        changed = Catalog.of([replace(KETTLE, **fields), STOVETOP, THERMOS], CATALOG.person)
        return input_hash(pair, changed, CHAT_MODEL)

    # What the judge reads of either item retires the verdict, and so does another model.
    assert with_kettle(functions=("boils water", "keeps water hot")) != first
    assert with_kettle(notes=()) != first
    assert with_kettle(days_between_uses=30.44) != first
    assert with_kettle(name="Kettle") != first
    assert input_hash(pair, CATALOG, "another/model") != first
    # A mark, a note about the person and the other items do not.
    assert with_kettle(mark="loved") == first
    assert input_hash(pair, Catalog.of([KETTLE, STOVETOP], []), CHAT_MODEL) == first
    assert input_hash(PAIRS[1], CATALOG, CHAT_MODEL) != first


def test_a_new_version_of_a_tuning_retires_the_verdicts_of_its_models_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pair = PAIRS[0]
    own = JudgeTuning(version=1, prompt="Another prompt.", reasoning_effort="high")
    monkeypatch.setitem(JUDGE_TUNINGS, "another/model", own)
    first = input_hash(pair, CATALOG, "another/model")
    of_the_default = input_hash(pair, CATALOG, CHAT_MODEL)
    without_a_tuning = input_hash(pair, CATALOG, "a-third/model")

    monkeypatch.setitem(JUDGE_TUNINGS, "another/model", replace(own, version=2))

    assert input_hash(pair, CATALOG, "another/model") != first
    assert input_hash(pair, CATALOG, CHAT_MODEL) == of_the_default
    assert input_hash(pair, CATALOG, "a-third/model") == without_a_tuning
    # A model without a tuning is judged under the default model's, and its verdicts go with it.
    monkeypatch.setitem(JUDGE_TUNINGS, CHAT_MODEL, replace(JUDGE_TUNINGS[CHAT_MODEL], version=99))
    assert input_hash(pair, CATALOG, "a-third/model") != without_a_tuning


async def test_the_judge_asks_the_chat_model_under_the_schema_and_returns_the_verdicts(
    outbound: respx.MockRouter, make_settings: Callable[..., Settings]
) -> None:
    answer = {"verdicts": [{"pair": 1} | verdict(first=True), {"pair": 9} | verdict()]}
    route = outbound.post(OPENROUTER_URL).respond(json=chat_completion(json.dumps(answer)))

    async with httpx.AsyncClient() as client:
        judged = await judge(client, make_settings(), PAIRS, CATALOG)

    body = json.loads(route.calls.last.request.content)
    assert body["model"] == CHAT_MODEL
    assert body["reasoning"] == {"effort": "medium"}
    assert body["provider"] == {"require_parameters": True}
    assert body["response_format"]["json_schema"] == {
        "name": "pair_verdicts",
        "strict": True,
        "schema": JUDGMENT_OUTPUT_SCHEMA,
    }
    assert [message["role"] for message in body["messages"]] == ["system", "user"]
    assert body["messages"][0]["content"] == JUDGMENT_PROMPT
    assert body["messages"][1]["content"] == build_judgment_input(PAIRS, CATALOG)
    assert judged.verdicts == {
        (KETTLE.id, STOVETOP.id): Verdict("Heating water", "", "", True, False)
    }
    assert judged.dropped == 1
    assert judged.usage is not None
    assert judged.usage.total_tokens == USAGE["total_tokens"]


async def test_a_model_with_a_tuning_of_its_own_is_asked_with_its_prompt_at_its_effort(
    outbound: respx.MockRouter,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(
        JUDGE_TUNINGS,
        "another/model",
        JudgeTuning(version=1, prompt="Another prompt.", reasoning_effort="high"),
    )
    route = outbound.post(OPENROUTER_URL).respond(json=chat_completion('{"verdicts": []}'))

    async with httpx.AsyncClient() as client:
        await judge(client, make_settings(chat_model="another/model"), PAIRS, CATALOG)
        await judge(client, make_settings(chat_model="a-third/model"), PAIRS, CATALOG)

    own, of_the_default = (json.loads(call.request.content) for call in route.calls)
    assert own["model"] == "another/model"
    assert own["messages"][0]["content"] == "Another prompt."
    assert own["reasoning"] == {"effort": "high"}
    # A model without a tuning is asked with the default model's prompt, at its own effort.
    assert of_the_default["model"] == "a-third/model"
    assert of_the_default["messages"][0]["content"] == JUDGMENT_PROMPT
    assert "reasoning" not in of_the_default


@pytest.mark.parametrize("content", ["", "not JSON", '{"verdicts": "none"}'])
async def test_an_answer_that_is_not_the_schemas_fails_with_what_it_billed(
    outbound: respx.MockRouter, make_settings: Callable[..., Settings], content: str
) -> None:
    outbound.post(OPENROUTER_URL).respond(json=chat_completion(content))

    async with httpx.AsyncClient() as client:
        with pytest.raises(ApiError) as failure:
            await judge(client, make_settings(), PAIRS, CATALOG)

    assert failure.value.code == "invalid_model_output"
    assert failure.value.usage is not None
    assert failure.value.usage.total_tokens == USAGE["total_tokens"]


def test_every_tuning_s_prompt_names_the_fields_of_the_answer() -> None:
    """The models share one schema, and each model's prompt is a text of its own."""
    fields = JUDGMENT_OUTPUT_SCHEMA["properties"]["verdicts"]["items"]["required"]
    for model, tuning in JUDGE_TUNINGS.items():
        assert [field for field in fields if field not in tuning.prompt] == [], model


def test_the_prompt_names_no_item_of_the_seed() -> None:
    """The eval judges the seed: an example from it in the prompt would teach the answer."""
    from app import seed

    names = [str(item["name"]) for item in json.loads((seed.SEED_DIR / "items.json").read_text())]
    for tuning in JUDGE_TUNINGS.values():
        assert [name for name in names if name.lower() in tuning.prompt.lower()] == []
