"""The weather recordings of the assistant checks: the file as it is written and read back, the
client that answers from it and from nothing else, and the recording against a mocked
Open-Meteo."""

import json
from datetime import UTC
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
import respx

from app.assistant.weather import FORECAST_URL, GEOCODING_URL, WeatherClient
from evals.assistant.weather import load_recordings, record, write_recordings
from tests.weather import LISBON, NOW, RECORDINGS, forecast_body, geocoding_body

pytestmark = pytest.mark.anyio


async def test_the_recorded_client_answers_the_recorded_requests_and_no_other() -> None:
    async with RECORDINGS.client() as http_client:
        client = WeatherClient(http_client, clock=lambda: NOW)

        place = await client.geocode("Lisbon")
        forecast = await client.forecast(place.location)

        assert place.name == "Lisbon, Lisbon District, Portugal"
        assert forecast.timezone == "Europe/Lisbon"
        with pytest.raises(LookupError, match=r"No recording answers .*name=Paris.* Record again"):
            await client.geocode("Paris")


def test_the_recordings_are_written_on_one_line_and_read_back(tmp_path: Path) -> None:
    path = tmp_path / "weather-recordings.json"

    write_recordings(path, RECORDINGS)

    assert load_recordings(path) == RECORDINGS
    assert path.read_text(encoding="utf-8").count("\n") == 1


@pytest.mark.parametrize(
    ("document", "message"),
    [
        ({"today": "2026-10-11", "answers": []}, "does not hold weather recordings"),
        (
            {"now": "2026-10-11T12:00:00", "today": "2026-10-11", "answers": []},
            "has a recording time without a timezone",
        ),
        ({"now": "2026-10-11T12:00:00+00:00", "today": "2026-10-11", "answers": [{}]}, "KeyError"),
    ],
    ids=["no-time", "naive-time", "bare-answer"],
)
def test_a_file_of_another_format_is_rejected(
    tmp_path: Path, document: dict[str, Any], message: str
) -> None:
    path = tmp_path / "weather-recordings.json"
    path.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(ValueError, match=message):
        load_recordings(path)


async def test_recording_asks_open_meteo_what_the_cases_ask(
    tmp_path: Path, outbound: respx.MockRouter
) -> None:
    outbound.get(FORECAST_URL).respond(json=forecast_body())
    outbound.get(GEOCODING_URL).respond(json=geocoding_body(**LISBON))
    path = tmp_path / "weather-recordings.json"

    recordings = await record(path)

    assert [
        (
            answer.url,
            {name: value for name, value in answer.params.items() if name != "hourly"},
            answer.status,
        )
        for answer in recordings.answers
    ] == [
        (
            FORECAST_URL,
            {"latitude": "56.95", "longitude": "24.11", "timezone": "auto", "forecast_days": "16"},
            200,
        ),
        (GEOCODING_URL, {"name": "Lisbon", "count": "1", "language": "en", "format": "json"}, 200),
        (
            FORECAST_URL,
            {
                "latitude": "38.72509",
                "longitude": "-9.1498",
                "timezone": "auto",
                "forecast_days": "16",
            },
            200,
        ),
    ]
    assert recordings.now.tzinfo is UTC
    assert recordings.today == recordings.now.astimezone(ZoneInfo("Europe/Riga")).date()
    assert load_recordings(path) == recordings
