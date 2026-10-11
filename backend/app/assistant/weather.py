"""Open-Meteo, the weather provider of What to wear (docs/adr/0018-open-meteo-weather.md): the
hourly forecast at a location, the geocoding of a place name, and the summary of a window of the
forecast, a part of a day in local hours, which the model reads instead of the hours."""

import asyncio
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from app.assistant.schemas import Location

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
# The hourly variables of the forecast, in the order of the fields of Hour
HOURLY = (
    "temperature_2m",
    "apparent_temperature",
    "precipitation",
    "precipitation_probability",
    "wind_gusts_10m",
    "weather_code",
)
# The forecast covers today and the days after it, in the location's time zone
FORECAST_DAYS = 16
TIMEOUT_SECONDS = 10
# The parts of a day, as local hours: the first, and the one after the last. The night runs past
# midnight, into the next day.
PARTS: dict[str, tuple[int, int]] = {
    "morning": (6, 12),
    "day": (12, 18),
    "evening": (18, 23),
    "night": (23, 30),
}
# A day without a part: the day without its night
WHOLE_DAY = (7, 22)
SOURCE = "Open-Meteo"
# How a result names the user's own location, so that no coordinate reaches the model
OWN_LOCATION = "your location"

# The WMO weather codes that Open-Meteo documents. A higher code is, by and large, worse weather,
# so the highest code of a window is its most severe.
WEATHER_CODES: dict[int, str] = {
    0: "clear sky",
    1: "mainly clear",
    2: "partly cloudy",
    3: "overcast",
    45: "fog",
    48: "rime fog",
    51: "light drizzle",
    53: "drizzle",
    55: "dense drizzle",
    56: "light freezing drizzle",
    57: "dense freezing drizzle",
    61: "light rain",
    63: "rain",
    65: "heavy rain",
    66: "light freezing rain",
    67: "heavy freezing rain",
    71: "light snow",
    73: "snow",
    75: "heavy snow",
    77: "snow grains",
    80: "light rain showers",
    81: "rain showers",
    82: "violent rain showers",
    85: "light snow showers",
    86: "heavy snow showers",
    95: "thunderstorm",
    96: "thunderstorm with hail",
    99: "thunderstorm with heavy hail",
}

_UNEXPECTED = "The weather service returned an unexpected response."


def _utc_now() -> datetime:
    return datetime.now(UTC)


class WeatherError(Exception):
    """Open-Meteo failed, knows no such place, or has no forecast for the window. The message
    goes to the model, and holds nothing from upstream."""


@dataclass(frozen=True)
class Place:
    """A geocoded place: its name for the model, and where the forecast is looked up."""

    name: str
    location: Location


@dataclass(frozen=True)
class Hour:
    """One hour of the forecast, from `time` in the location's local time. A value is None when
    the provider has none, at the far end of the forecast."""

    time: datetime
    temperature: float | None
    feels_like: float | None
    precipitation: float | None
    probability: float | None
    gust: float | None
    code: int | None


@dataclass(frozen=True)
class Forecast:
    """The hourly forecast at one location, in its time zone, from the first hour of today."""

    timezone: str
    utc_offset: timedelta
    hours: list[Hour]

    @property
    def first_day(self) -> date:
        return self.hours[0].time.date()

    @property
    def last_day(self) -> date:
        return self.hours[-1].time.date()


class _Hourly(BaseModel):
    time: list[str]
    temperature_2m: list[float | None]
    apparent_temperature: list[float | None]
    precipitation: list[float | None]
    precipitation_probability: list[float | None]
    wind_gusts_10m: list[float | None]
    weather_code: list[int | None]


class _ForecastPayload(BaseModel):
    timezone: str
    utc_offset_seconds: int
    hourly: _Hourly


class _GeocodingResult(BaseModel):
    name: str
    latitude: float
    longitude: float
    admin1: str | None = None
    country: str | None = None


class _GeocodingPayload(BaseModel):
    # Absent when nothing matched
    results: list[_GeocodingResult] = []


class WeatherClient:
    """Open-Meteo through the app's HTTP client. `clock` gives the current time, by which the
    summary of a window of today leaves the past hours out; the tests set it."""

    def __init__(
        self,
        http_client: httpx.AsyncClient,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self.http_client = http_client
        self.clock = clock

    def now(self) -> datetime:
        return self.clock()

    async def geocode(self, place: str) -> Place:
        """The first place that Open-Meteo's geocoding finds for `place`, named with its region
        and its country. Raises WeatherError when it finds none."""
        payload = await self._get(
            GEOCODING_URL, {"name": place, "count": 1, "language": "en", "format": "json"}
        )
        try:
            found = _GeocodingPayload.model_validate(payload)
        except ValidationError:
            raise WeatherError(_UNEXPECTED) from None
        if not found.results:
            raise WeatherError(
                f"No place named {place!r} is known. Ask the user for the city, or a larger place."
            )
        result = found.results[0]
        parts = [result.name]
        if result.admin1 and result.admin1 != result.name:
            parts.append(result.admin1)
        if result.country:
            parts.append(result.country)
        return Place(
            ", ".join(parts), Location(latitude=result.latitude, longitude=result.longitude)
        )

    async def forecast(self, location: Location) -> Forecast:
        """The hourly forecast at `location` for FORECAST_DAYS, in its time zone. Raises
        WeatherError."""
        payload = await self._get(
            FORECAST_URL,
            {
                "latitude": location.latitude,
                "longitude": location.longitude,
                "hourly": ",".join(HOURLY),
                "timezone": "auto",
                "forecast_days": FORECAST_DAYS,
            },
        )
        try:
            found = _ForecastPayload.model_validate(payload)
            columns = [getattr(found.hourly, name) for name in HOURLY]
            if not found.hourly.time:
                raise ValueError
            hours = [
                Hour(datetime.fromisoformat(time), *values)
                for time, *values in zip(found.hourly.time, *columns, strict=True)
            ]
        except (ValidationError, ValueError):
            raise WeatherError(_UNEXPECTED) from None
        return Forecast(found.timezone, timedelta(seconds=found.utc_offset_seconds), hours)

    async def _get(self, url: str, params: dict[str, Any]) -> Any:
        try:
            async with asyncio.timeout(TIMEOUT_SECONDS):
                response = await self.http_client.get(url, params=params, timeout=TIMEOUT_SECONDS)
        except (TimeoutError, httpx.TimeoutException):
            raise WeatherError("The weather service did not answer in time.") from None
        except httpx.HTTPError as error:
            raise WeatherError(
                f"The weather service could not be reached ({type(error).__name__})."
            ) from error
        if not response.is_success:
            # The body says why, such as a parameter out of range, which only a request of ours
            # could cause. The model needs none of it.
            raise WeatherError(f"The weather service answered HTTP {response.status_code}.")
        try:
            return response.json()
        except ValueError:
            raise WeatherError(_UNEXPECTED) from None


def summarize(forecast: Forecast, day: date, part: str | None, now: datetime) -> dict[str, Any]:
    """The summary of one window of `forecast`: `part` of `day`, or the day without its night,
    less the hours before `now`. The temperature as a range, measured and felt, the precipitation
    as a sum with the hours it falls in and its highest probability, the strongest gust, and the
    most severe weather code, in words.

    Raises WeatherError for a day outside the forecast, a window that has passed, or one without
    data.
    """
    if not forecast.first_day <= day <= forecast.last_day:
        raise WeatherError(
            f"No forecast for {day}: the forecast covers {forecast.first_day} to "
            f"{forecast.last_day}."
        )
    first, last = PARTS[part] if part else WHOLE_DAY
    midnight = datetime.combine(day, datetime.min.time())
    begin, end = midnight + timedelta(hours=first), midnight + timedelta(hours=last)
    local_now = now.astimezone(UTC).replace(tzinfo=None) + forecast.utc_offset
    current_hour = local_now.replace(minute=0, second=0, microsecond=0)
    if current_hour >= end:
        raise WeatherError(f"{_window(day, part).capitalize()} has passed.")
    hours = [
        hour
        for hour in forecast.hours
        if max(begin, current_hour) <= hour.time < end and hour.temperature is not None
    ]
    if not hours:
        raise WeatherError(f"The forecast has no data for {_window(day, part)} yet.")
    temperatures = _known(hour.temperature for hour in hours)
    feels_like = _known(hour.feels_like for hour in hours)
    wet = [hour for hour in hours if hour.precipitation]
    probabilities = _known(hour.probability for hour in hours)
    gusts = _known(hour.gust for hour in hours)
    codes = _known(hour.code for hour in hours)
    return {
        "day": day.isoformat(),
        "part": part,
        "hours": _span(hours[0].time, hours[-1].time + timedelta(hours=1)),
        "temperatureC": _range(temperatures),
        "feelsLikeC": _range(feels_like) if feels_like else None,
        "precipitationMm": round(sum(hour.precipitation or 0 for hour in wet), 1),
        "precipitationHours": _spans([hour.time for hour in wet]) if wet else None,
        "precipitationProbabilityMax": round(max(probabilities)) if probabilities else None,
        "windGustMaxKmh": round(max(gusts)) if gusts else None,
        "weather": _describe(max(codes)) if codes else None,
    }


def _window(day: date, part: str | None) -> str:
    return f"the {part} of {day}" if part else f"the day of {day}"


def _known[T](values: Iterable[T | None]) -> list[T]:
    return [value for value in values if value is not None]


def _range(values: list[float]) -> dict[str, int]:
    return {"min": round(min(values)), "max": round(max(values))}


def _describe(code: int) -> str:
    return WEATHER_CODES.get(code, f"weather code {code}")


def _span(begin: datetime, end: datetime) -> str:
    return f"{begin:%H:%M}-{end:%H:%M}"


def _spans(times: list[datetime]) -> str:
    """Consecutive hours as spans, such as `14:00-17:00, 20:00-21:00`."""
    spans: list[list[datetime]] = []
    for time in times:
        if spans and spans[-1][1] == time:
            spans[-1][1] = time + timedelta(hours=1)
        else:
            spans.append([time, time + timedelta(hours=1)])
    return ", ".join(_span(begin, end) for begin, end in spans)
