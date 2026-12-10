"""The summary of the assistant conversation: the call that folds the exchanges leaving the
conversation into it, under the model's tuning, with the items by their handles, and what it does
with the model's answer."""

import json
import uuid
from collections.abc import Callable

import httpx
import pytest
import respx

from app.assistant.history import Exchange
from app.assistant.schemas import CitedItem
from app.assistant.summary import (
    MAX_SUMMARY_LENGTH,
    SUMMARY_MAX_TOKENS,
    SUMMARY_PROMPT,
    summarize,
)
from app.catalog.handles import handle
from app.config import Settings
from app.errors import ApiError
from tests.assistant import plain_answer
from tests.helpers import CHAT_MODEL, OPENROUTER_URL, completion

pytestmark = pytest.mark.anyio

KETTLE = uuid.uuid4()


def kettle_exchange() -> Exchange:
    answer = plain_answer("Your kettle is in the kitchen.", "Shall I list the rest?")
    cited = [CitedItem(id=KETTLE, name="Electric kettle")]
    return Exchange(uuid.uuid4(), "Where is my kettle?", answer.model_copy(update={"items": cited}))


async def test_the_call_reads_the_summary_so_far_and_the_exchanges_with_the_items_handles(
    outbound: respx.MockRouter, make_settings: Callable[..., Settings]
) -> None:
    route = outbound.post(OPENROUTER_URL).respond(json=completion("  A new summary.\n"))
    exchanges = [kettle_exchange(), Exchange(uuid.uuid4(), "Thanks", plain_answer("Welcome."))]

    async with httpx.AsyncClient() as client:
        text, usage = await summarize(
            client, make_settings(), "They own a kettle.", exchanges, {KETTLE: handle(1)}
        )

    assert text == "A new summary."
    assert usage is not None and usage.model == CHAT_MODEL
    body = json.loads(route.calls.last.request.content)
    assert (body["model"], body["reasoning"], body["max_tokens"]) == (
        CHAT_MODEL,
        {"effort": "low"},
        SUMMARY_MAX_TOKENS,
    )
    assert body["messages"] == [
        {"role": "system", "content": SUMMARY_PROMPT},
        {
            "role": "user",
            "content": "# The summary so far\n\nThey own a kettle.\n\n"
            "# The exchanges that leave the conversation, oldest first\n\n"
            "Person: Where is my kettle?\n"
            "Assistant: Your kettle is in the kitchen.\n\nShall I list the rest?\n\n"
            f"Items named: Electric kettle ({handle(1)})\n\n"
            "Person: Thanks\nAssistant: Welcome.",
        },
    ]


async def test_a_model_without_a_tuning_runs_on_the_default_models_prompt_at_its_own_effort(
    outbound: respx.MockRouter, make_settings: Callable[..., Settings]
) -> None:
    route = outbound.post(OPENROUTER_URL).respond(json=completion("A summary."))

    async with httpx.AsyncClient() as client:
        await summarize(client, make_settings(chat_model="another/model"), None, [], {})

    body = json.loads(route.calls.last.request.content)
    assert body["model"] == "another/model"
    assert "reasoning" not in body
    assert body["messages"][0]["content"] == SUMMARY_PROMPT
    assert body["messages"][1]["content"].startswith("# The summary so far\n\nNone yet.\n\n")


async def test_a_long_summary_is_clipped(
    outbound: respx.MockRouter, make_settings: Callable[..., Settings]
) -> None:
    outbound.post(OPENROUTER_URL).respond(json=completion("word " * MAX_SUMMARY_LENGTH))

    async with httpx.AsyncClient() as client:
        text, _ = await summarize(client, make_settings(), None, [kettle_exchange()], {})

    assert len(text) <= MAX_SUMMARY_LENGTH
    assert text.startswith("word word") and not text.endswith(" ")


async def test_an_empty_summary_is_invalid_output_with_what_the_call_billed(
    outbound: respx.MockRouter, make_settings: Callable[..., Settings]
) -> None:
    outbound.post(OPENROUTER_URL).respond(json=completion(" \n "))

    async with httpx.AsyncClient() as client:
        with pytest.raises(ApiError) as raised:
            await summarize(client, make_settings(), None, [kettle_exchange()], {})

    assert raised.value.code == "invalid_model_output"
    assert raised.value.usage is not None
