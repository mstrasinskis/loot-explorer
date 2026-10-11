"""Open-Meteo, recorded for the assistant checks: its answers to the requests that the What to
wear cases make, kept in weather-recordings.json beside the cases, so that the checks never
reach the weather service, and the weather of a case stays the same from run to run. The clock
of the checks stands at the time of the recording, and the date of today where the user is,
which the app sends with each request, is the recording's.

To record again, with the network and no key, because Open-Meteo is free:

    uv run python -m evals.assistant.weather

It asks the forecast at the location of the cases, and the geocoding and the forecast of each
place they name, and writes the file. A new recording changes the cases' weather, so the rules
of the cases are checked against it afterwards.
"""

import asyncio
import json
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from app.assistant.schemas import Location
from app.assistant.weather import WeatherClient

RECORDINGS_PATH = Path(__file__).resolve().parent / "weather-recordings.json"

# The location of the cases that have one, as the app sends it: the seed's owner in Riga,
# rounded to two decimals as the browser rounds
LOCATION = Location(latitude=56.95, longitude=24.11)
# The places that the cases name
PLACES = ("Lisbon",)
# Where the user is, for the date of today at the recording
TIMEZONE = "Europe/Riga"


@dataclass(frozen=True)
class Recorded:
    """One answer of Open-Meteo, to the request with these parameters."""

    url: str
    params: dict[str, str]
    status: int
    body: Any


@dataclass(frozen=True)
class WeatherRecordings:
    """What the weather tool gets in the checks: the time of the recording, the date of today
    where the user is, and the answers."""

    now: datetime
    today: date
    answers: list[Recorded]

    def client(self) -> httpx.AsyncClient:
        """An HTTP client that answers from the recordings, and fails for any other request."""
        return httpx.AsyncClient(transport=httpx.MockTransport(self._answer))

    def _answer(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url.copy_with(query=None))
        params = dict(request.url.params)
        for answer in self.answers:
            # A request with the recorded parameters, and no fewer: a new parameter of the
            # client, such as another hourly variable, needs a new recording.
            if answer.url == url and answer.params.items() <= params.items():
                return httpx.Response(answer.status, json=answer.body)
        raise LookupError(
            f"No recording answers {request.url}. Record again: python -m evals.assistant.weather"
        )


def load_recordings(path: Path = RECORDINGS_PATH) -> WeatherRecordings:
    """Read the recordings. Raises OSError, or ValueError for a file of another format."""
    document = json.loads(path.read_text(encoding="utf-8"))
    try:
        now = datetime.fromisoformat(document["now"])
        recordings = WeatherRecordings(
            now,
            date.fromisoformat(document["today"]),
            [
                Recorded(answer["url"], answer["params"], answer["status"], answer["body"])
                for answer in document["answers"]
            ],
        )
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(f"{path.name} does not hold weather recordings: {error!r}") from None
    if now.tzinfo is None:
        raise ValueError(f"{path.name} has a recording time without a timezone.")
    return recordings


async def record(path: Path = RECORDINGS_PATH) -> WeatherRecordings:
    """Ask Open-Meteo what the cases ask, and write its answers to `path`."""
    answers: list[Recorded] = []

    async def keep(response: httpx.Response) -> None:
        await response.aread()
        request = response.request
        answers.append(
            Recorded(
                str(request.url.copy_with(query=None)),
                dict(request.url.params),
                response.status_code,
                response.json(),
            )
        )

    now = datetime.now(UTC).replace(microsecond=0)
    async with httpx.AsyncClient(event_hooks={"response": [keep]}) as http_client:
        client = WeatherClient(http_client)
        await client.forecast(LOCATION)
        for place in PLACES:
            found = await client.geocode(place)
            await client.forecast(found.location)
    recordings = WeatherRecordings(now, now.astimezone(ZoneInfo(TIMEZONE)).date(), answers)
    write_recordings(path, recordings)
    return recordings


def write_recordings(path: Path, recordings: WeatherRecordings) -> None:
    """Write the recordings as load_recordings() reads them, on one line: a recording is data,
    and a new one replaces the whole file."""
    document = {
        "now": recordings.now.isoformat(),
        "today": recordings.today.isoformat(),
        "answers": [asdict(answer) for answer in recordings.answers],
    }
    path.write_text(json.dumps(document, separators=(",", ":")) + "\n", encoding="utf-8")


def main() -> int:
    recordings = asyncio.run(record())
    print(
        f"Recorded {len(recordings.answers)} answers at {recordings.now.isoformat()}, "
        f"today {recordings.today.isoformat()}, to {RECORDINGS_PATH}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
