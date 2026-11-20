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
from app.auth.schemas import CreateAccountRequest
from app.before_you_buy.schemas import BeforeYouBuyMessageInput, BeforeYouBuySessionStart
from app.catalog.schemas import ItemInput
from app.config import Settings
from app.decluttering.schemas import DeclutteringMessageInput
from app.search.schemas import DuplicatesRequest
from app.seed import read_seed_items
from app.transcription.duration import audio_seconds
from app.transcription.service import MAX_AUDIO_SECONDS, detect_audio_format
from app.uploads import detect_image_type
from evals.smoke import checks
from evals.smoke import run as smoke_run
from evals.smoke.checks import CHECKS, KINDLE, Outcome, Smoke
from tests.conftest import TEST_ENCRYPTION_KEY

pytestmark = pytest.mark.anyio

TARGET = "5eed0000-0000-4000-8000-000000000057"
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
        "offersDecluttering": False,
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
            TARGET: {"name": "Canvas tote bag", "purchasePrice": 15, "functions": []},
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
            case "POST /api/photos/check":
                if not good:
                    return httpx.Response(200, json={"usage": None})
                return failure(422, "personal_data", categories=["name", "address"])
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
            case "POST /api/decluttering/sessions":
                if not good:
                    return stream({"type": "nothing", "reason": "no_replacements"})
                assessment = {"verdict": "confident", "why": "Another bag carries the same."}
                turn = {"reply": "Your tote bag looks spare.", "question": None}
                session = {
                    "id": str(uuid.uuid4()),
                    "target": {"itemId": TARGET, "assessment": assessment},
                    "messages": [{"text": "Start", "turn": turn}],
                }
                opening = {"type": "step", "step": "opening"}
                return stream(opening, {"type": "session", "session": session})
            case "POST /api/decluttering/sessions/{id}/messages":
                body(request, DeclutteringMessageInput)
                return httpx.Response(200, json={"reply": "Try a trial.", "question": None})
            case "POST /api/before-you-buy/sessions":
                body(request, BeforeYouBuySessionStart)
                turn = {"reply": "You own a rain jacket.", "itemIds": [KINDLE] if good else []}
                session = {"id": str(uuid.uuid4()), "messages": [{"text": "Start", "turn": turn}]}
                return httpx.Response(201, json=session)
            case "POST /api/before-you-buy/sessions/{id}/messages":
                body(request, BeforeYouBuyMessageInput)
                return httpx.Response(200, json={"reply": "Your yellow one keeps you dry."})
            case "POST /api/accounts":
                created = body(request, CreateAccountRequest)
                assert created.signup_password == SIGNUP_PASSWORD
                return httpx.Response(201, json={"secret": f"loot_{secrets.token_hex(16)}"})
            case "PUT /api/items/{id}":
                item = body(request, ItemInput)
                self.items[request.url.path.rsplit("/", 1)[1]] = {
                    "name": item.name,
                    "functions": [{"text": "boils water"}] if good else [],
                }
                return httpx.Response(201, json={})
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
            case "Help me declutter my bags":
                result = answer(offersDecluttering=True)
            case "I'm thinking of buying a black rain jacket":
                result = answer(purchase=checks.BLACK_RAIN_JACKET)
            case _:
                raise AssertionError(f"No check asks {request.text!r}")
        steps = [{"type": "step", "toolCall": call} for call in result["toolCalls"]]
        return stream(*steps, {"type": "answer", "answer": result})


def smoke_on(app: FakeApp) -> Smoke:
    api = httpx.AsyncClient(transport=httpx.MockTransport(app), base_url="http://smoke")
    return Smoke(api, date(2026, 10, 20), ["loot_seed"], SIGNUP_PASSWORD)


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


async def test_a_check_fails_on_an_answer_of_another_shape() -> None:
    async def check(smoke: Smoke) -> Outcome:
        response = await smoke.api.get("/api/usage")
        return Outcome([], response.json()["reply"])

    outcome = await smoke_run.run_check(check, smoke_on(FakeApp("working")))

    assert outcome.failures == ["the answer has another shape: KeyError 'reply'"]


async def test_the_run_stops_once_the_spend_reaches_the_cap() -> None:
    lines: list[str] = []
    smoke = smoke_on(FakeApp("working"))
    names = ["privacy-check", "recognition", "duplicates"]

    # Each check spends a tenth of a cent, and the setup a cent.
    results = await smoke_run.run_all(
        smoke, {name: CHECKS[name] for name in names}, 0.01, 0.0115, lines.append
    )

    assert [check.name for check in results.checks] == ["privacy-check", "recognition"]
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


def test_the_recordings_and_the_photos_are_what_the_app_accepts() -> None:
    for recording in (checks.ENGLISH_RECORDING, checks.RUSSIAN_RECORDING):
        data = recording.read_bytes()
        audio_format = detect_audio_format(data)
        assert audio_format is not None
        seconds = audio_seconds(data, audio_format)
        assert seconds is not None and seconds < MAX_AUDIO_SECONDS
    for photo in (checks.KITCHEN_AND_TOOLS, checks.PARCEL_LABEL):
        assert detect_image_type(photo.read_bytes()) is not None


def test_the_checks_need_the_key(make_settings: Callable[..., Settings]) -> None:
    assert smoke_run.main([], settings=make_settings(openrouter_api_key=None)) == 1


def test_the_instance_of_a_run_gets_a_key_and_a_sign_up_password_of_its_own(
    make_settings: Callable[..., Settings], tmp_path: Path
) -> None:
    configured = make_settings(encryption_key_previous=TEST_ENCRYPTION_KEY)

    first, second = (smoke_run.smoke_settings(configured, tmp_path) for _ in range(2))

    for settings in (first, second):
        # As the settings would check them from the environment
        Settings(
            _env_file=None,
            encryption_key=settings.encryption_key,
            signup_password=settings.signup_password,
        )
        assert settings.encryption_key_previous is None
    assert first.encryption_key != configured.encryption_key
    assert first.encryption_key != second.encryption_key
    assert first.signup_password != second.signup_password


async def test_the_setup_signs_in_to_the_seed_account(
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The setup offline, with the embeddings mocked and no check run: the seed and the library
    in a new database, and the app served on it with the seed account signed in."""
    settings = smoke_run.smoke_settings(make_settings(), tmp_path / "smoke")
    seen: list[Smoke] = []
    listed: list[httpx.Response] = []

    async def no_checks(smoke: Smoke, *args: object) -> smoke_run.Results:
        seen.append(smoke)
        listed.append(await smoke.api.get("/api/items"))
        return smoke_run.Results(0.0)

    monkeypatch.setattr(smoke_run, "run_all", no_checks)

    await smoke_run.run_smoke(settings, 0.30, lambda line: None)

    [smoke] = seen
    assert listed[0].status_code == 200
    assert len(listed[0].json()["items"]) == len(SEED_ITEMS)
    assert smoke.signup_password == settings.signup_password.get_secret_value()
    assert len(smoke.secrets) == 1
