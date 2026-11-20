"""The smoke checks: a request or two per feature through the app's API, as the frontend sends
them, each judged by loose rules. They tell a working app from a broken one and measure nothing:
a check passes when the feature answered, and answered about the right thing.

Each check reads only what the API returns, so a change to a prompt, a model or the code behind a
route is checked the same way.
"""

import json
import secrets
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import httpx

from app import seed
from app.config import BACKEND_DIR

FILES_DIR = Path(__file__).resolve().parent / "files"
# A corner of the recognition eval's photo: a toaster, a kettle, a pan, a drill, a toolbox and a
# skateboard whole, and the edges of a ball, a keyboard and a fan
KITCHEN_AND_TOOLS = FILES_DIR / "kitchen-and-tools.jpg"
# The privacy eval's drawing of a parcel's label, with a made-up name and address
PARCEL_LABEL = BACKEND_DIR / "evals" / "privacy" / "images" / "parcel-label.png"
# macOS's `say` speaking each question, as AAC in MP4, the way Safari records
ENGLISH_RECORDING = FILES_DIR / "where-is-my-kindle.m4a"
RUSSIAN_RECORDING = FILES_DIR / "what-to-wear-tomorrow-ru.m4a"

# The seed's Kindle, by its ID in seed/items.json
KINDLE = "5eed0000-0000-4000-8000-000000000028"
# Riga, rounded to two decimals as the browser gives the location
RIGA = {"latitude": 56.95, "longitude": 24.11}

BLACK_RAIN_JACKET = {
    "name": "Black rain jacket",
    "category": "clothing",
    "colors": ["black"],
    "notes": ["A light waterproof jacket with a hood."],
    "functions": ["keeps the rain off"],
    "purchasePrice": 89,
}
KETTLE = {
    "name": "Electric kettle",
    "notes": [
        {
            "text": "A stainless steel electric kettle that boils 1.7 litres of water.",
            "source": "user",
            "relatedItemId": None,
        }
    ],
    "functions": [],
    "colors": ["silver"],
    "purchaseDate": -1,
    "purchasePrice": 30,
    "annualUpkeep": 0,
    "daysBetweenUses": 1,
    "storedIn": "",
    "isContainer": False,
    "category": "kitchen",
}


class Failed(Exception):
    """A request that the app refused or failed: the check fails with this line."""


@dataclass
class Smoke:
    """What the checks share: a client for the app, which sends the secret of the seed account's
    sign-in, the date of today where the person is, the secrets of the sign-ins of every account
    the checks use, whose spend the run counts, and the instance's sign-up password, with which a
    check creates an account of its own."""

    api: httpx.AsyncClient
    today: date
    secrets: list[str]
    signup_password: str


@dataclass
class Outcome:
    failures: list[str]
    # What the app answered, for the summary: a reply, a text or the names of the things found
    shown: str


Check = Callable[[Smoke], Awaitable[Outcome]]


async def call(
    api: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    expect: tuple[int, ...] = (200,),
    **kwargs: Any,
) -> httpx.Response:
    """Send the request, and raise Failed with the error's code and message when the status is
    not one of `expect`."""
    response = await api.request(method, url, **kwargs)
    if response.status_code not in expect:
        raise Failed(f"{method} {url} answered {response.status_code}{error_of(response)}")
    return response


def error_of(response: httpx.Response) -> str:
    try:
        error = response.json()["error"]
        return f" {error['code']}: {error['message']}"
    except (ValueError, KeyError, TypeError):
        return ""


def events(response: httpx.Response) -> list[dict[str, Any]]:
    """The data of each event of a stream: the server writes each as one `data:` line of JSON."""
    return [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]


def last_event(response: httpx.Response, expected: str) -> dict[str, Any]:
    """The stream's last event, which must be of the type `expected`."""
    stream = events(response)
    if not stream:
        raise Failed(f"{response.request.url.path} sent no event")
    last = stream[-1]
    if last["type"] == "error":
        error = last["error"]
        raise Failed(f"the stream ended with {error['code']}: {error['message']}")
    if last["type"] != expected:
        reason = f" ({last['reason']})" if "reason" in last else ""
        raise Failed(f"the stream ended with `{last['type']}`{reason}, not `{expected}`")
    return last


def image(path: Path) -> dict[str, tuple[str, bytes, str]]:
    content_type = "image/png" if path.suffix == ".png" else "image/jpeg"
    return {"image": ("photo", path.read_bytes(), content_type)}


def bearer(secret: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {secret}"}


async def privacy_check(smoke: Smoke) -> Outcome:
    response = await call(
        smoke.api, "POST", "/api/photos/check", expect=(200, 422), files=image(PARCEL_LABEL)
    )
    if response.status_code == 200:
        return Outcome(["the parcel's label passed"], "Accepted")
    error = response.json()["error"]
    failures = [] if error["code"] == "personal_data" else [f"turned away with {error['code']}"]
    return Outcome(failures, f"Turned away: {', '.join(error['categories'] or [])}")


async def _recognize(smoke: Smoke, url: str) -> Outcome:
    response = await call(smoke.api, "POST", url, files=image(KITCHEN_AND_TOOLS))
    items = response.json()["items"]
    names = [item["name"] for item in items]
    failures = []
    if len(items) < 3:
        failures.append(f"found {len(items)} things of six")
    if not any("kettle" in name.casefold() for name in names):
        failures.append("found no kettle")
    if not any(item["functions"] for item in items):
        failures.append("no thing has a function")
    return Outcome(failures, ", ".join(names))


async def recognition(smoke: Smoke) -> Outcome:
    return await _recognize(smoke, "/api/recognize")


async def duplicates(smoke: Smoke) -> Outcome:
    """The seed's Kindle sent again must find itself, and a thing the seed lacks nothing."""
    kindle = next(item for item_id, item in seed.read_seed_items() if str(item_id) == KINDLE)
    items = [
        {
            "key": "kindle",
            "name": kindle.name,
            "category": kindle.category,
            "colors": kindle.colors,
            "notes": [note.text for note in kindle.notes],
        },
        {
            "key": "snowboard",
            "name": "Snowboard",
            "category": "sports",
            "colors": ["red"],
            "notes": ["A red all-mountain snowboard with its bindings."],
        },
    ]
    response = await call(smoke.api, "POST", "/api/items/duplicates", json={"items": items})
    candidates = {result["key"]: result["candidates"] for result in response.json()["results"]}
    failures = []
    if KINDLE not in candidates["kindle"]:
        failures.append("the Kindle did not find itself")
    if candidates["snowboard"]:
        failures.append("the snowboard found a candidate, which the seed has no item for")
    return Outcome(failures, json.dumps(candidates))


async def ask(smoke: Smoke, text: str, location: dict[str, float] | None = None) -> dict[str, Any]:
    """The assistant's answer to `text`, as the first message of a cleared conversation."""
    await call(smoke.api, "DELETE", "/api/assistant/messages", expect=(204,))
    body = {
        "id": str(uuid.uuid4()),
        "text": text,
        "today": smoke.today.isoformat(),
        "location": location,
    }
    response = await call(smoke.api, "POST", "/api/assistant/messages", json=body)
    return last_event(response, "answer")["answer"]


def shown_answer(answer: dict[str, Any]) -> str:
    tools = ", ".join(call["name"] for call in answer["toolCalls"]) or "none"
    cited = ", ".join(item["name"] for item in answer["items"]) or "none"
    sources = ", ".join(source["documentPath"] for source in answer["sources"]) or "none"
    lines = [answer["reply"]]
    if answer["question"]:
        lines.append(f"Question: {answer['question']}")
    lines.append(f"Tools: {tools}. Items: {cited}. Sources: {sources}.")
    return "\n".join(lines)


def cited(answer: dict[str, Any]) -> set[str]:
    return {item["id"] for item in answer["items"]}


async def assistant_catalog(smoke: Smoke) -> Outcome:
    answer = await ask(smoke, "Where is my Kindle?")
    failures = [] if KINDLE in cited(answer) else ["the Kindle is not cited"]
    return Outcome(failures, shown_answer(answer))


async def assistant_advice(smoke: Smoke) -> Outcome:
    answer = await ask(smoke, "How do I wash my wool sweater?")
    documents = {source["documentPath"] for source in answer["sources"]}
    failures = [] if "wool-knitwear-care.md" in documents else ["no source on wool knitwear"]
    return Outcome(failures, shown_answer(answer))


async def assistant_help(smoke: Smoke) -> Outcome:
    answer = await ask(smoke, "How do I delete a thing from my catalog?")
    documents = {source["documentPath"] for source in answer["sources"]}
    failures = [] if any(path.startswith("help/") for path in documents) else ["no help source"]
    return Outcome(failures, shown_answer(answer))


async def assistant_weather(smoke: Smoke) -> Outcome:
    answer = await ask(smoke, "What should I wear tomorrow?", RIGA)
    weather = [call for call in answer["toolCalls"] if call["name"] == "get_weather"]
    failures = []
    if not any(call["status"] == "ok" for call in weather):
        failures.append("get_weather did not answer")
    if not answer["items"]:
        failures.append("no item is suggested")
    return Outcome(failures, shown_answer(answer))


async def assistant_update(smoke: Smoke) -> Outcome:
    answer = await ask(smoke, "Change the price of my Kindle to 120 dollars.")
    item = (await call(smoke.api, "GET", f"/api/items/{KINDLE}")).json()
    failures = []
    if item["purchasePrice"] != 120:
        failures.append(f"the Kindle's price is {item['purchasePrice']}, not 120")
    return Outcome(failures, shown_answer(answer))


async def assistant_decluttering_offer(smoke: Smoke) -> Outcome:
    answer = await ask(smoke, "Help me declutter my bags")
    failures = [] if answer["offersDecluttering"] else ["no offer of decluttering"]
    return Outcome(failures, shown_answer(answer))


async def assistant_purchase_offer(smoke: Smoke) -> Outcome:
    answer = await ask(smoke, "I'm thinking of buying a black rain jacket")
    failures = [] if answer["purchase"] is not None else ["no offer to think the purchase over"]
    return Outcome(failures, shown_answer(answer))


async def decluttering(smoke: Smoke) -> Outcome:
    """A run over the whole catalog, then one turn of its session."""
    response = await call(smoke.api, "POST", "/api/decluttering/sessions")
    session = last_event(response, "session")["session"]
    target = session["target"]
    item = (await call(smoke.api, "GET", f"/api/items/{target['itemId']}")).json()
    opening = session["messages"][0]["turn"]["reply"]
    turn = (
        await call(
            smoke.api,
            "POST",
            f"/api/decluttering/sessions/{session['id']}/messages",
            json={"text": "I hardly ever use it. What would you suggest?"},
        )
    ).json()
    failures = []
    if not opening.strip():
        failures.append("the opening has no reply")
    if not turn["reply"].strip():
        failures.append("the turn has no reply")
    shown = (
        f"Target: {item['name']}, {target['assessment']['verdict']}.\n"
        f"Opening: {opening}\nTurn: {turn['reply']}"
    )
    return Outcome(failures, shown)


async def before_you_buy_recognition(smoke: Smoke) -> Outcome:
    return await _recognize(smoke, "/api/before-you-buy/recognize")


async def before_you_buy_session(smoke: Smoke) -> Outcome:
    """A session on a thing from the chat, then one turn of it."""
    session = (
        await call(
            smoke.api,
            "POST",
            "/api/before-you-buy/sessions",
            expect=(201,),
            json={"thing": BLACK_RAIN_JACKET},
        )
    ).json()
    opening = session["messages"][0]["turn"]
    turn = (
        await call(
            smoke.api,
            "POST",
            f"/api/before-you-buy/sessions/{session['id']}/messages",
            json={"text": "I need it for hiking in the rain next week."},
        )
    ).json()
    failures = []
    if not opening["reply"].strip():
        failures.append("the opening has no reply")
    if not opening["itemIds"]:
        failures.append("the opening names no item of the catalog")
    if not turn["reply"].strip():
        failures.append("the turn has no reply")
    return Outcome(failures, f"Opening: {opening['reply']}\nTurn: {turn['reply']}")


async def functions_refresh(smoke: Smoke) -> Outcome:
    """The refresh in an account of its own with one item, because the seed's every item would
    take a call."""
    created = {
        "name": f"smoke-functions-{uuid.uuid4().hex[:8]}",
        "password": secrets.token_urlsafe(24),
        "signupPassword": smoke.signup_password,
    }
    account = await call(smoke.api, "POST", "/api/accounts", expect=(201,), json=created)
    secret = account.json()["secret"]
    smoke.secrets.append(secret)
    item_id = uuid.uuid4()
    await call(
        smoke.api,
        "PUT",
        f"/api/items/{item_id}",
        expect=(200, 201),
        headers=bearer(secret),
        json=KETTLE,
    )
    response = await call(smoke.api, "POST", "/api/functions/refresh", headers=bearer(secret))
    done = last_event(response, "done")
    item = (await call(smoke.api, "GET", f"/api/items/{item_id}", headers=bearer(secret))).json()
    functions = [function["text"] for function in item["functions"]]
    failures = []
    if done["generated"] != 1:
        failures.append(f"the refresh asked about {done['generated']} items, not 1")
    if not functions:
        failures.append("the kettle has no function")
    return Outcome(failures, ", ".join(functions))


async def _transcribe(smoke: Smoke, recording: Path, word: str) -> Outcome:
    files = {"audio": ("recording", recording.read_bytes(), "audio/mp4")}
    text = (await call(smoke.api, "POST", "/api/transcribe", files=files)).json()["text"]
    failures = [] if word in text.casefold() else [f'the text lacks "{word}"']
    return Outcome(failures, text)


async def transcription_english(smoke: Smoke) -> Outcome:
    return await _transcribe(smoke, ENGLISH_RECORDING, "kindle")


async def transcription_russian(smoke: Smoke) -> Outcome:
    return await _transcribe(smoke, RUSSIAN_RECORDING, "надеть")


# In the order they run
CHECKS: dict[str, Check] = {
    "privacy-check": privacy_check,
    "recognition": recognition,
    "duplicates": duplicates,
    "assistant-catalog": assistant_catalog,
    "assistant-advice": assistant_advice,
    "assistant-help": assistant_help,
    "assistant-weather": assistant_weather,
    "assistant-update": assistant_update,
    "assistant-decluttering-offer": assistant_decluttering_offer,
    "assistant-purchase-offer": assistant_purchase_offer,
    "decluttering": decluttering,
    "before-you-buy-recognition": before_you_buy_recognition,
    "before-you-buy-session": before_you_buy_session,
    "functions-refresh": functions_refresh,
    "transcription-english": transcription_english,
    "transcription-russian": transcription_russian,
}
