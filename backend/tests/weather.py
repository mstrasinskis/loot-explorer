"""Open-Meteo's responses for the tests, in the shapes recorded on 2026-10-11
(docs/adr/0018-open-meteo-weather.md): a forecast whose hours a test sets, the geocoding of a
place, and the answers for no place and for a refused request."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

from app.assistant.weather import FORECAST_URL, GEOCODING_URL, HOURLY
from evals.assistant.weather import Recorded, WeatherRecordings

# The forecast's first day, today where the forecast is, and a moment of it: 09:30 UTC, which
# is 12:30 in Riga
FIRST_DAY = date(2026, 10, 11)
NOW = datetime(2026, 10, 11, 9, 30, tzinfo=UTC)
UTC_OFFSET_SECONDS = 3 * 3600
# What every hour holds unless a test sets otherwise: 10 degrees, feeling like 8, dry, a light
# wind, overcast
DEFAULT_HOUR: dict[str, Any] = {
    "temperature_2m": 10.0,
    "apparent_temperature": 8.0,
    "precipitation": 0.0,
    "precipitation_probability": 0,
    "wind_gusts_10m": 20.0,
    "weather_code": 3,
}
NO_PLACE: dict[str, Any] = {"generationtime_ms": 0.14}
REFUSED: dict[str, Any] = {
    "error": True,
    "reason": "Latitude must be in range of -90 to 90°. Given: 999.0.",
}


def forecast_body(
    first_day: date = FIRST_DAY,
    days: int = 16,
    hours: dict[str, dict[str, Any]] | None = None,
    *,
    timezone: str = "Europe/Riga",
    utc_offset_seconds: int = UTC_OFFSET_SECONDS,
    null_from: str | None = None,
) -> dict[str, Any]:
    """A forecast of `days` from `first_day`: DEFAULT_HOUR everywhere but in `hours`, which maps
    a local time such as `2026-10-12T14:00` to the values that differ, and None from `null_from`
    on, as the far end of a real forecast is."""
    times = [
        (datetime.combine(first_day, datetime.min.time()) + timedelta(hours=index)).strftime(
            "%Y-%m-%dT%H:%M"
        )
        for index in range(days * 24)
    ]
    hourly: dict[str, list[Any]] = {"time": times}
    for name in HOURLY:
        hourly[name] = [
            None
            if null_from is not None and time >= null_from
            else (hours or {}).get(time, {}).get(name, DEFAULT_HOUR[name])
            for time in times
        ]
    return {
        "latitude": 56.95295,
        "longitude": 24.111404,
        "generationtime_ms": 1.16,
        "utc_offset_seconds": utc_offset_seconds,
        "timezone": timezone,
        "timezone_abbreviation": "GMT+3",
        "elevation": 18.0,
        "hourly_units": {
            "time": "iso8601",
            "temperature_2m": "°C",
            "apparent_temperature": "°C",
            "precipitation": "mm",
            "precipitation_probability": "%",
            "wind_gusts_10m": "km/h",
            "weather_code": "wmo code",
        },
        "hourly": hourly,
    }


def geocoding_body(
    name: str = "Riga",
    latitude: float = 56.946,
    longitude: float = 24.10589,
    *,
    admin1: str | None = "Riga",
    country: str | None = "Latvia",
) -> dict[str, Any]:
    """The geocoding of one place, the first result of a search."""
    result: dict[str, Any] = {
        "id": 456172,
        "name": name,
        "latitude": latitude,
        "longitude": longitude,
        "elevation": 6.0,
        "feature_code": "PPLC",
        "country_code": "LV",
        "timezone": "Europe/Riga",
        "population": 742572,
    }
    if admin1 is not None:
        result["admin1"] = admin1
    if country is not None:
        result["country"] = country
    return {"results": [result], "generationtime_ms": 0.49}


# What Open-Meteo answered for Lisbon, as the geocoding names it
LISBON = {
    "name": "Lisbon",
    "latitude": 38.72509,
    "longitude": -9.1498,
    "admin1": "Lisbon District",
    "country": "Portugal",
}

# The weather recordings of the assistant checks, as the tests know them: the forecast at the
# checks' location, and the geocoding and the forecast of Lisbon, from the bodies above
RECORDINGS = WeatherRecordings(
    NOW,
    FIRST_DAY,
    [
        Recorded(FORECAST_URL, {"latitude": "56.95", "longitude": "24.11"}, 200, forecast_body()),
        Recorded(GEOCODING_URL, {"name": "Lisbon"}, 200, geocoding_body(**LISBON)),
        Recorded(
            FORECAST_URL,
            {"latitude": "38.72509", "longitude": "-9.1498"},
            200,
            forecast_body(timezone="Europe/Lisbon", utc_offset_seconds=3600),
        ),
    ],
)
