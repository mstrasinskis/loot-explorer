"""The modes of an account's chats, quick and thorough, each on a model of its own
(docs/adr/0038-quick-and-thorough-chats.md): the account's mode in the API, the models that the
lifespan builds, and the model that the assistant and the Before you buy sessions run on."""

import json
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from langchain_openrouter import ChatOpenRouter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.assistant.agent import build_assistant_model
from app.assistant.prompt import ASSISTANT_TUNINGS
from app.before_you_buy.prompt import BEFORE_YOU_BUY_TUNINGS
from app.config import DEFAULT_THOROUGH_CHAT_MODEL, Settings
from app.errors import ApiError
from app.knowledge.store import get_knowledge_store
from app.llm.chat import ChatModel, account_model, chat_model_ids, mode_model, offers_chat_modes
from app.llm.tuning import Tuning, tuned_for
from app.models import Account, UsageRecord
from tests.assistant import as_chat_model, reply, scripted, tool_calls
from tests.conftest import bearer, create_account
from tests.helpers import CHAT_MODEL
from tests.items import new_id

pytestmark = pytest.mark.anyio

THOROUGH = DEFAULT_THOROUGH_CHAT_MODEL
MODE_PATH = "/api/accounts/me/chat-mode"
# An instance whose two settings name one model, which offers no choice
ONE_MODEL = {"thorough_chat_model": CHAT_MODEL}


@pytest.fixture
def app_settings(make_settings: Any, request: pytest.FixtureRequest) -> Settings:
    """The app's settings, with the overrides of a test that parametrizes them."""
    return make_settings(**getattr(request, "param", {}))


async def chat_mode(api: httpx.AsyncClient, secret: str) -> str | None:
    response = await api.get("/api/accounts/me", headers=bearer(secret))
    assert response.status_code == 200
    return response.json()["chatMode"]


async def set_mode(api: httpx.AsyncClient, secret: str, mode: str) -> httpx.Response:
    return await api.put(MODE_PATH, json={"chatMode": mode}, headers=bearer(secret))


async def billed_models(db_connection: AsyncConnection) -> list[tuple[str, str]]:
    result = await db_connection.execute(
        select(UsageRecord.kind, UsageRecord.model).order_by(UsageRecord.id)
    )
    return [(kind, model) for kind, model in result]


async def ask(api: httpx.AsyncClient, secret: str) -> dict[str, Any]:
    """The assistant's answer to a message, the last event of its stream."""
    response = await api.post(
        "/api/assistant/messages",
        json={"id": new_id(), "text": "What do I own?"},
        headers=bearer(secret),
    )
    assert response.status_code == 200
    events = [line for line in response.text.splitlines() if line.startswith("data: ")]
    last = json.loads(events[-1].removeprefix("data: "))
    assert last["type"] == "answer"
    return last["answer"]


def test_the_thorough_mode_runs_on_its_own_model_and_the_quick_one_on_the_chat_model(
    make_settings: Any,
) -> None:
    settings = make_settings()

    assert offers_chat_modes(settings)
    assert chat_model_ids(settings) == [CHAT_MODEL, THOROUGH]
    assert mode_model(settings, "quick") == CHAT_MODEL
    assert mode_model(settings, "thorough") == THOROUGH
    # One model in both settings offers no choice, and is built once.
    one = make_settings(**ONE_MODEL)
    assert not offers_chat_modes(one)
    assert chat_model_ids(one) == [CHAT_MODEL]
    assert mode_model(one, "thorough") == CHAT_MODEL


def test_without_a_key_there_is_no_model_of_either_mode(make_settings: Any) -> None:
    for mode in ["quick", "thorough"]:
        with pytest.raises(ApiError) as error:
            account_model(None, make_settings(), mode)
        assert error.value.code == "not_configured"


async def test_the_lifespan_builds_each_chats_model_for_both_modes_under_their_tunings(
    app: FastAPI, api: httpx.AsyncClient
) -> None:
    for use, tunings in [
        (app.state.assistant_models, ASSISTANT_TUNINGS),
        (app.state.before_you_buy_models, BEFORE_YOU_BUY_TUNINGS),
    ]:
        assert list(use) == [CHAT_MODEL, THOROUGH]
        for model_id, model in use.items():
            assert isinstance(model, ChatModel)
            assert model.id == model_id
            assert isinstance(model.llm, ChatOpenRouter)
            assert model.llm.model_name == model_id
            assert model.llm.reasoning == {"effort": tuned_for(tunings, model_id).reasoning_effort}


async def test_a_tuning_of_the_thorough_model_gives_its_effort(
    make_settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(
        ASSISTANT_TUNINGS, THOROUGH, Tuning(prompt="Rules.\n", reasoning_effort="low")
    )
    async with httpx.AsyncClient() as client:
        model = build_assistant_model(client, make_settings(), THOROUGH)

    assert isinstance(model.llm, ChatOpenRouter)
    assert model.llm.reasoning == {"effort": "low"}


async def test_an_account_starts_thorough_and_chooses_its_mode_for_itself_alone(
    api: httpx.AsyncClient,
) -> None:
    secret = await create_account(api)
    other = await create_account(api)
    assert await chat_mode(api, secret) == "thorough"

    response = await set_mode(api, secret, "quick")

    assert response.status_code == 204
    assert await chat_mode(api, secret) == "quick"
    assert await chat_mode(api, other) == "thorough"
    assert (await set_mode(api, secret, "thorough")).status_code == 204
    assert await chat_mode(api, secret) == "thorough"


async def test_an_unknown_mode_is_refused(api: httpx.AsyncClient) -> None:
    secret = await create_account(api)

    for body in [{"chatMode": "fast"}, {"chatMode": None}, {}, {"chatMode": "quick", "x": 1}]:
        response = await api.put(MODE_PATH, json=body, headers=bearer(secret))
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "invalid_request"
    assert await chat_mode(api, secret) == "thorough"


@pytest.mark.parametrize("app_settings", [ONE_MODEL], indirect=True)
async def test_an_instance_of_one_model_offers_no_mode_and_keeps_the_one_chosen(
    app: FastAPI, api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    secret = await create_account(api)
    assert await chat_mode(api, secret) is None
    assert list(app.state.assistant_models) == [CHAT_MODEL]
    assert list(app.state.before_you_buy_models) == [CHAT_MODEL]

    assert (await set_mode(api, secret, "quick")).status_code == 204

    assert await chat_mode(api, secret) is None
    # Kept for the day the instance offers the mode
    assert (await db_connection.execute(select(Account.chat_mode))).scalar_one() == "quick"
    app.dependency_overrides[get_knowledge_store] = lambda: None
    app.state.assistant_models = {CHAT_MODEL: as_chat_model(scripted(reply("Here.")))}
    assert (await ask(api, secret))["usage"]["model"] == CHAT_MODEL


async def test_the_assistant_runs_on_the_model_of_the_accounts_mode(
    app: FastAPI, api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    app.dependency_overrides[get_knowledge_store] = lambda: None
    quick = scripted(reply("A quick answer."))
    thorough = scripted(reply("A thorough answer."))
    app.state.assistant_models = {
        CHAT_MODEL: as_chat_model(quick),
        THOROUGH: as_chat_model(thorough, THOROUGH),
    }
    secret = await create_account(api)

    first = await ask(api, secret)
    assert (await set_mode(api, secret, "quick")).status_code == 204
    second = await ask(api, secret)

    assert (first["reply"], first["usage"]["model"]) == ("A thorough answer.", THOROUGH)
    assert (second["reply"], second["usage"]["model"]) == ("A quick answer.", CHAT_MODEL)
    assert (len(quick.calls), len(thorough.calls)) == (1, 1)
    assert await billed_models(db_connection) == [("chat", THOROUGH), ("chat", CHAT_MODEL)]


async def test_a_before_you_buy_session_runs_on_the_model_of_the_accounts_mode(
    app: FastAPI, api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    app.dependency_overrides[get_knowledge_store] = lambda: None
    arguments = {"item_ids": [], "chunk_ids": [], "question": "What is it for?"}
    quick = scripted(tool_calls(("Turn", {"reply": "Nothing like it yet.", **arguments})))
    thorough = scripted(tool_calls(("Turn", {"reply": "Nothing like it here.", **arguments})))
    app.state.before_you_buy_models = {
        CHAT_MODEL: as_chat_model(quick),
        THOROUGH: as_chat_model(thorough, THOROUGH),
    }
    secret = await create_account(api)
    assert (await set_mode(api, secret, "quick")).status_code == 204
    thing = {"name": "Black rain jacket", "category": "clothing", "colors": [], "notes": []}

    response = await api.post(
        "/api/before-you-buy/sessions", json={"thing": thing}, headers=bearer(secret)
    )

    assert response.status_code == 201
    body = response.json()
    assert body["messages"][0]["turn"]["reply"] == "Nothing like it yet."
    assert body["usage"]["model"] == CHAT_MODEL
    assert (len(quick.calls), len(thorough.calls)) == (1, 0)
    assert ("before_you_buy", CHAT_MODEL) in await billed_models(db_connection)
