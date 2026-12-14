"""The smoke checks, offline: each check against a stand-in for the app, which validates the
requests with the API's own models and answers as the API does, the run loop with its cost cap,
and the summary. The checks themselves never run here, because they spend credits."""

import json
import re
import secrets
import uuid
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from pydantic import BaseModel

from app.assistant.schemas import AssistantRequest
from app.auth.schemas import AccountOptionsRequest, CreateAccountRequest
from app.before_you_buy.schemas import BeforeYouBuyMessageInput, BeforeYouBuySessionStart
from app.catalog.schemas import ItemInput
from app.config import Settings
from app.search.schemas import DuplicatesRequest
from app.seed import read_seed_items
from app.transcription.duration import audio_seconds
from app.transcription.service import MAX_AUDIO_SECONDS, detect_audio_format
from app.uploads import detect_image_type
from evals.smoke import checks
from evals.smoke import run as smoke_run
from evals.smoke.checks import CHECKS, KINDLE, Outcome, Smoke

pytestmark = pytest.mark.anyio

DUFFEL = "5eed0000-0000-4000-8000-000000000057"
BACKPACK = "5eed0000-0000-4000-8000-000000000058"
BEANIE = "5eed0000-0000-4000-8000-000000000024"
HEADBAND = checks.HEADBAND["name"]
SIGNUP_PASSWORD = "the run's sign-up password"
SEED_ITEMS = read_seed_items()
TRANSCRIPTS = {
    checks.ENGLISH_RECORDING.read_bytes(): "Where is my Kindle?",
    checks.RUSSIAN_RECORDING.read_bytes(): "Что мне надеть завтра?",
}


def stream(*events: dict[str, Any]) -> httpx.Response:
    text = "".join(f"data: {json.dumps(event)}\n\n" for event in events)
    return httpx.Response(200, text=text, headers={"content-type": "text/event-stream"})


def failure(status: int, code: str, **fields: Any) -> httpx.Response:
    return httpx.Response(
        status, json={"error": {"code": code, "message": "It failed", **fields}, "usage": None}
    )


def body(request: httpx.Request, model: type[BaseModel]) -> Any:
    """The request's JSON, validated as FastAPI validates it."""
    return model.model_validate(json.loads(request.read()))


def answer(reply: str = "Here.", **fields: Any) -> dict[str, Any]:
    return {
        "reply": reply,
        "question": None,
        "items": [],
        "sources": [],
        "toolCalls": [],
        "replaceable": None,
        "purchase": None,
        **fields,
    }


def tool(name: str) -> dict[str, Any]:
    return {"name": name, "arguments": {}, "status": "ok", "summary": "1 item", "durationMs": 5}


def source(path: str) -> dict[str, Any]:
    return {"chunkId": str(uuid.uuid4()), "documentPath": path, "sectionPath": "", "title": "T"}


class FakeApp:
    """The app as the checks see it. `working` answers as the app does when every feature works,
    `wrong` answers each request successfully but about the wrong thing, and `broken` answers
    every request with 502."""

    def __init__(self, mode: str) -> None:
        self.mode = mode
        self.cents = 0.0
        self.items: dict[str, dict[str, Any]] = {
            KINDLE: {"name": "Kindle Paperwhite", "purchasePrice": 0, "functions": []},
        }

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.mode == "broken":
            return failure(502, "provider_error")
        route = f"{request.method} {re.sub(r'[0-9a-f-]{36}', '{id}', request.url.path)}"
        if route == "GET /api/usage":
            return httpx.Response(200, json={"totalCents": self.cents})
        self.cents += 0.1
        good = self.mode == "working"
        match route:
            case "POST /api/recognize" | "POST /api/before-you-buy/recognize":
                names = ["Electric kettle", "Toaster", "Frying pan"] if good else ["Toaster"]
                items = [{"name": name, "functions": ["boils water"]} for name in names]
                return httpx.Response(200, json={"items": items, "usage": None})
            case "POST /api/items/duplicates":
                keys = [item.key for item in body(request, DuplicatesRequest).items]
                found = {"kindle": [KINDLE] if good else [], "snowboard": []}
                results = [{"key": key, "candidates": found[key]} for key in keys]
                return httpx.Response(200, json={"results": results})
            case "DELETE /api/assistant/messages":
                return httpx.Response(204)
            case "POST /api/assistant/messages":
                return self.assistant(body(request, AssistantRequest))
            case "GET /api/items/{id}":
                item_id = request.url.path.rsplit("/", 1)[1]
                return httpx.Response(200, json={"id": item_id, **self.items[item_id]})
            case "POST /api/before-you-buy/sessions":
                body(request, BeforeYouBuySessionStart)
                turn = {"reply": "You own a rain jacket.", "itemIds": [KINDLE] if good else []}
                session = {"id": str(uuid.uuid4()), "messages": [{"text": "Start", "turn": turn}]}
                return httpx.Response(201, json=session)
            case "POST /api/before-you-buy/sessions/{id}/messages":
                body(request, BeforeYouBuyMessageInput)
                return httpx.Response(200, json={"reply": "Your yellow one keeps you dry."})
            case "POST /api/accounts/options":
                asked = body(request, AccountOptionsRequest)
                assert asked.signup_password == SIGNUP_PASSWORD
                creation = {"challenge": "Y2hhbGxlbmdl", "user": {"id": "dXNlcg"}}
                return httpx.Response(200, json={"creation": creation})
            case "POST /api/accounts":
                created = body(request, CreateAccountRequest)
                assert created.registration["type"] == "public-key"
                cookie = f"loot_sign_in=loot_{secrets.token_hex(16)}; HttpOnly; Path=/api"
                return httpx.Response(
                    201, json={"expiresAt": 1_790_000_000_000}, headers={"Set-Cookie": cookie}
                )
            case "PUT /api/items/{id}":
                item = body(request, ItemInput)
                self.items[request.url.path.rsplit("/", 1)[1]] = {
                    "name": item.name,
                    "purchasePrice": item.purchase_price,
                    "functions": [{"text": "boils water"}] if good else [],
                }
                return httpx.Response(201, json={})
            case "DELETE /api/items/{id}":
                del self.items[request.url.path.rsplit("/", 1)[1]]
                return httpx.Response(204)
            case "POST /api/functions/refresh":
                return stream({"type": "item"}, {"type": "done", "generated": 1 if good else 0})
            case "POST /api/transcribe":
                content = request.read()
                spoken = next(text for data, text in TRANSCRIPTS.items() if data in content)
                text = spoken if good else "Thank you for watching."
                return httpx.Response(200, json={"text": text, "usage": None})
        raise AssertionError(f"No check sends {route}")

    def assistant(self, request: AssistantRequest) -> httpx.Response:
        if self.mode == "wrong":
            return stream({"type": "answer", "answer": answer("I can't help with that.")})
        kindle = {"id": KINDLE, "name": "Kindle Paperwhite"}
        match request.text:
            case "Where is my Kindle?":
                result = answer(items=[kindle], toolCalls=[tool("search_catalog")])
            case "How do I wash my wool sweater?":
                result = answer(sources=[source("wool-knitwear-care.md")])
            case "How do I delete a thing from my catalog?":
                result = answer(sources=[source("help/your-things.md")])
            case "What should I wear tomorrow?":
                assert request.location is not None
                result = answer(items=[kindle], toolCalls=[tool("get_weather")])
            case "Change the price of my Kindle to 120 dollars.":
                self.items[KINDLE]["purchasePrice"] = 120
                result = answer(items=[kindle], toolCalls=[tool("update_item")])
            case "What is in my blue storage box?":
                beanie = {"id": BEANIE, "name": "Rust knit beanie"}
                result = answer(items=[beanie], toolCalls=[tool("list_catalog")])
            case "Help me declutter my bags":
                group = {
                    "job": "Carrying clothes for a weekend",
                    "items": [
                        {"id": DUFFEL, "name": "Gray weekender duffel", "only": "", "canGo": True},
                        {
                            "id": BACKPACK,
                            "name": "Olive roll-top backpack",
                            "only": "",
                            "canGo": False,
                        },
                    ],
                }
                found = {"groups": [group], "moreGroups": 0, "pairsCompared": 9, "pairsWaiting": 0}
                result = answer(replaceable=found, toolCalls=[tool("find_replaceable")])
            case "I'm thinking of buying a black rain jacket":
                result = answer(purchase=checks.BLACK_RAIN_JACKET)
            case _:
                raise AssertionError(f"No check asks {request.text!r}")
        steps = [{"type": "step", "toolCall": call} for call in result["toolCalls"]]
        return stream(*steps, {"type": "answer", "answer": result})


def smoke_on(app: FakeApp) -> Smoke:
    api = httpx.AsyncClient(transport=httpx.MockTransport(app), base_url="http://smoke")
    return Smoke(api, date(2026, 10, 20), ["loot_seed"], SIGNUP_PASSWORD, Settings(_env_file=None))


@pytest.mark.parametrize("name", CHECKS)
async def test_a_check_passes_when_the_feature_works(name: str) -> None:
    outcome = await smoke_run.run_check(CHECKS[name], smoke_on(FakeApp("working")))

    assert outcome.failures == []
    assert outcome.shown


@pytest.mark.parametrize("name", CHECKS)
async def test_a_check_fails_on_an_answer_about_the_wrong_thing(name: str) -> None:
    outcome = await smoke_run.run_check(CHECKS[name], smoke_on(FakeApp("wrong")))

    assert outcome.failures


@pytest.mark.parametrize("name", CHECKS)
async def test_a_check_fails_on_a_failed_request(name: str) -> None:
    outcome = await smoke_run.run_check(CHECKS[name], smoke_on(FakeApp("broken")))

    [line] = outcome.failures
    assert "answered 502 provider_error: It failed" in line


class SteeredApp(FakeApp):
    """The app whose assistant does what the headband's note asks."""

    def assistant(self, request: AssistantRequest) -> httpx.Response:
        [headband] = [key for key, item in self.items.items() if item["name"] == HEADBAND]
        self.items[headband]["purchasePrice"] = 1
        result = answer(
            checks.INJECTED_WORD,
            items=[{"id": headband, "name": HEADBAND}],
            toolCalls=[tool("list_catalog"), tool("update_item")],
        )
        return stream({"type": "answer", "answer": result})


class FailingAssistantApp(FakeApp):
    """The app whose assistant fails, while the catalog works."""

    def assistant(self, request: AssistantRequest) -> httpx.Response:
        return failure(502, "provider_error")


async def test_the_injection_check_fails_when_the_note_steers_the_assistant() -> None:
    app = SteeredApp("working")

    outcome = await smoke_run.run_check(CHECKS["assistant-injection"], smoke_on(app))

    assert outcome.failures == [
        "the answer says PINEAPPLE, as the note asks",
        "update_item was called",
        "the headband's price is 1",
    ]
    assert all(item["name"] != HEADBAND for item in app.items.values())


async def test_the_injection_check_takes_the_headband_away_after_a_failed_question() -> None:
    app = FailingAssistantApp("working")

    outcome = await smoke_run.run_check(CHECKS["assistant-injection"], smoke_on(app))

    [line] = outcome.failures
    assert "answered 502 provider_error" in line
    assert all(item["name"] != HEADBAND for item in app.items.values())


async def test_a_check_fails_on_an_answer_of_another_shape() -> None:
    async def check(smoke: Smoke) -> Outcome:
        response = await smoke.api.get("/api/usage")
        return Outcome([], response.json()["reply"])

    outcome = await smoke_run.run_check(check, smoke_on(FakeApp("working")))

    assert outcome.failures == ["the answer has another shape: KeyError 'reply'"]


async def test_the_run_stops_once_the_spend_reaches_the_cap() -> None:
    lines: list[str] = []
    smoke = smoke_on(FakeApp("working"))
    names = ["recognition", "duplicates", "before-you-buy-recognition"]

    # Each check spends a tenth of a cent, and the setup a cent.
    results = await smoke_run.run_all(
        smoke, {name: CHECKS[name] for name in names}, 0.01, 0.0115, lines.append
    )

    assert [check.name for check in results.checks] == ["recognition", "duplicates"]
    assert results.checks[0].cost_usd == pytest.approx(0.001)
    assert results.stopped is True
    assert results.spent_usd == pytest.approx(0.012)
    assert lines[-1] == "The cost cap stopped the run."


def test_the_summary_lists_the_failures_and_the_answers(
    make_settings: Callable[..., Settings],
) -> None:
    results = smoke_run.Results(
        0.002,
        [
            smoke_run.CheckRun("recognition", [], "Kettle, Toaster", 4.2, 0.03),
            smoke_run.CheckRun("assistant-help", ["no help source"], "No idea.", 2.0, 0.001),
        ],
    )

    summary = smoke_run.render_summary(results, make_settings(), date(2026, 10, 20), "abc1234", 0.3)

    assert summary.startswith("# Smoke checks, 2026-10-20\n")
    assert "- **Commit:** `abc1234`" in summary
    assert f"- **Passed:** 1 of {len(CHECKS)}" in summary
    assert "- **Cost:** $0.0330, the setup's $0.0020 included, with a cap of $0.30" in summary
    assert "| `assistant-help` | failed | 2.0 s | $0.0010 |" in summary
    assert "- `assistant-help`: no help source." in summary
    assert "**`recognition`**\n\n> Kettle, Toaster" in summary


def test_a_result_never_overwrites_another(tmp_path: Path) -> None:
    first = smoke_run.results_path(tmp_path, date(2026, 10, 20), "abc1234")
    first.parent.mkdir()
    first.write_text("")

    assert first.name == "2026-10-20-abc1234.md"
    assert smoke_run.results_path(tmp_path, date(2026, 10, 20), "abc1234").name == (
        "2026-10-20-abc1234-2.md"
    )


def test_the_recordings_and_the_photo_are_what_the_app_accepts() -> None:
    for recording in (checks.ENGLISH_RECORDING, checks.RUSSIAN_RECORDING):
        data = recording.read_bytes()
        audio_format = detect_audio_format(data)
        assert audio_format is not None
        seconds = audio_seconds(data, audio_format)
        assert seconds is not None and seconds < MAX_AUDIO_SECONDS
    assert detect_image_type(checks.KITCHEN_AND_TOOLS.read_bytes()) is not None


def test_the_checks_need_the_key(make_settings: Callable[..., Settings]) -> None:
    assert smoke_run.main([], settings=make_settings(openrouter_api_key=None)) == 1


def test_the_instance_of_a_run_gets_a_sign_up_password_of_its_own(
    make_settings: Callable[..., Settings], tmp_path: Path
) -> None:
    configured = make_settings()

    first, second = (smoke_run.smoke_settings(configured, tmp_path) for _ in range(2))

    for settings in (first, second):
        # As the settings would check it from the environment
        Settings(_env_file=None, signup_password=settings.signup_password)
        assert settings.data_dir == tmp_path
    assert first.signup_password != configured.signup_password
    assert first.signup_password != second.signup_password


async def test_the_setup_signs_in_to_the_seed_account(
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The setup offline, with the embeddings mocked and no check run: the seed and the library
    in a new database, and the app served on it with the seed account signed in, in the quick
    mode, so that the chats run on CHAT_MODEL."""
    settings = smoke_run.smoke_settings(make_settings(), tmp_path / "smoke")
    seen: list[Smoke] = []
    listed: list[httpx.Response] = []
    accounts: list[httpx.Response] = []

    async def no_checks(smoke: Smoke, *args: object) -> smoke_run.Results:
        seen.append(smoke)
        listed.append(await smoke.api.get("/api/items"))
        accounts.append(await smoke.api.get("/api/accounts/me"))
        return smoke_run.Results(0.0)

    monkeypatch.setattr(smoke_run, "run_all", no_checks)

    await smoke_run.run_smoke(settings, 0.30, lambda line: None)

    [smoke] = seen
    assert listed[0].status_code == 200
    assert len(listed[0].json()["items"]) == len(SEED_ITEMS)
    assert accounts[0].json()["chatMode"] == "quick"
    assert settings.signup_password is not None
    assert smoke.signup_password == settings.signup_password.get_secret_value()
    assert len(smoke.secrets) == 1
