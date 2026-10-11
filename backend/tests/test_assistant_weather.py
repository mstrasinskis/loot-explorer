"""Open-Meteo's client and the summary of a window: the requests it sends and what it parses,
the place it names, its errors with nothing from upstream, the parts of the day with the night
across midnight, the hours already past, a day outside the forecast, the far end without data,
and the values of a summary."""

from collections.abc import AsyncIterator, Iterator
from datetime import date, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx

from app.assistant.schemas import Location
from app.assistant.weather import (
    FORECAST_URL,
    GEOCODING_URL,
    Forecast,
    Hour,
    Place,
    WeatherClient,
    WeatherError,
    summarize,
)
from tests.weather import FIRST_DAY, NO_PLACE, NOW, REFUSED, forecast_body, geocoding_body

pytestmark = pytest.mark.anyio

RIGA = Location(latitude=56.95, longitude=24.11)
TOMORROW = date(2026, 10, 12)
UNEXPECTED = "The weather service returned an unexpected response."


@pytest.fixture
async def client() -> AsyncIterator[WeatherClient]:
    async with httpx.AsyncClient() as http_client:
        yield WeatherClient(http_client, clock=lambda: NOW)


@pytest.fixture
def open_meteo() -> Iterator[respx.MockRouter]:
    with respx.MockRouter(assert_all_called=False) as router:
        yield router


async def forecast_of(
    client: WeatherClient, open_meteo: respx.MockRouter, body: dict[str, Any]
) -> Forecast:
    open_meteo.get(FORECAST_URL).respond(json=body)
    return await client.forecast(RIGA)


async def test_the_forecast_request_and_what_it_parses(
    client: WeatherClient, open_meteo: respx.MockRouter
) -> None:
    route = open_meteo.get(FORECAST_URL).respond(json=forecast_body(null_from="2026-10-26T04:00"))

    forecast = await client.forecast(RIGA)

    assert dict(route.calls.last.request.url.params) == {
        "latitude": "56.95",
        "longitude": "24.11",
        "hourly": "temperature_2m,apparent_temperature,precipitation,"
        "precipitation_probability,wind_gusts_10m,weather_code",
        "timezone": "auto",
        "forecast_days": "16",
    }
    assert (forecast.timezone, forecast.utc_offset) == ("Europe/Riga", timedelta(hours=3))
    assert (forecast.first_day, forecast.last_day) == (FIRST_DAY, date(2026, 10, 26))
    assert len(forecast.hours) == 16 * 24
    assert forecast.hours[0] == Hour(datetime(2026, 10, 11, 0, 0), 10.0, 8.0, 0.0, 0, 20.0, 3)
    assert forecast.hours[-1] == Hour(datetime(2026, 10, 26, 23, 0), *[None] * 6)


async def test_the_geocoding_request_and_the_place_it_names(
    client: WeatherClient, open_meteo: respx.MockRouter
) -> None:
    route = open_meteo.get(GEOCODING_URL).respond(json=geocoding_body())

    place = await client.geocode("Riga")

    assert dict(route.calls.last.request.url.params) == {
        "name": "Riga",
        "count": "1",
        "language": "en",
        "format": "json",
    }
    # The region is the city's own name, so the name skips it
    assert place == Place("Riga, Latvia", Location(latitude=56.946, longitude=24.10589))


async def test_a_place_is_named_with_its_region_when_the_region_differs(
    client: WeatherClient, open_meteo: respx.MockRouter
) -> None:
    open_meteo.get(GEOCODING_URL).respond(
        json=geocoding_body("Springfield", 39.8, -89.64, admin1="Illinois", country="United States")
    )

    place = await client.geocode("Springfield")

    assert place.name == "Springfield, Illinois, United States"


async def test_an_unknown_place_is_an_error(
    client: WeatherClient, open_meteo: respx.MockRouter
) -> None:
    open_meteo.get(GEOCODING_URL).respond(json=NO_PLACE)

    with pytest.raises(WeatherError) as error:
        await client.geocode("Xyzzy")

    assert (
        str(error.value)
        == "No place named 'Xyzzy' is known. Ask the user for the city, or a larger place."
    )


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (httpx.Response(400, json=REFUSED), "The weather service answered HTTP 400."),
        (httpx.Response(503, text="down"), "The weather service answered HTTP 503."),
        (httpx.Response(200, text="<html>"), UNEXPECTED),
        (httpx.Response(200, json={"timezone": "Europe/Riga"}), UNEXPECTED),
        (httpx.Response(200, json=forecast_body(days=0)), UNEXPECTED),
        (httpx.ReadTimeout("slow"), "The weather service did not answer in time."),
        (
            httpx.ConnectError("refused"),
            "The weather service could not be reached (ConnectError).",
        ),
    ],
    ids=["refused", "down", "html", "no-hours", "empty", "timeout", "connection"],
)
async def test_a_failed_request_is_an_error_with_nothing_from_upstream(
    client: WeatherClient,
    open_meteo: respx.MockRouter,
    answer: httpx.Response | Exception,
    message: str,
) -> None:
    open_meteo.get(FORECAST_URL).mock(side_effect=[answer])

    with pytest.raises(WeatherError) as error:
        await client.forecast(RIGA)

    assert str(error.value) == message


async def test_the_day_without_a_part_is_the_day_without_its_night(
    client: WeatherClient, open_meteo: respx.MockRouter
) -> None:
    hours = {
        # Before the window, and after it: left out
        "2026-10-12T06:00": {
            "temperature_2m": 1.0,
            "apparent_temperature": -3.0,
            "weather_code": 71,
        },
        "2026-10-12T22:00": {"temperature_2m": 20.0, "weather_code": 95},
        # A cold start, a mild afternoon, showers, then rain with a gust, and drizzle at night
        "2026-10-12T07:00": {"temperature_2m": 4.4, "apparent_temperature": 1.6},
        "2026-10-12T14:00": {"temperature_2m": 12.6, "apparent_temperature": 11.2},
        "2026-10-12T15:00": {
            "precipitation": 0.8,
            "precipitation_probability": 70,
            "weather_code": 80,
        },
        "2026-10-12T16:00": {
            "precipitation": 1.3,
            "precipitation_probability": 45,
            "weather_code": 61,
            "wind_gusts_10m": 44.6,
        },
        "2026-10-12T20:00": {
            "precipitation": 0.2,
            "precipitation_probability": 30,
            "weather_code": 51,
        },
    }
    forecast = await forecast_of(client, open_meteo, forecast_body(hours=hours))

    assert summarize(forecast, TOMORROW, None, NOW) == {
        "day": "2026-10-12",
        "part": None,
        "hours": "07:00-22:00",
        "temperatureC": {"min": 4, "max": 13},
        "feelsLikeC": {"min": 2, "max": 11},
        "precipitationMm": 2.3,
        "precipitationHours": "15:00-17:00, 20:00-21:00",
        "precipitationProbabilityMax": 70,
        "windGustMaxKmh": 45,
        "weather": "light rain showers",
    }


@pytest.mark.parametrize(
    ("part", "span", "lowest", "highest"),
    [
        ("morning", "06:00-12:00", 6, 11),
        ("day", "12:00-18:00", 12, 17),
        ("evening", "18:00-23:00", 18, 22),
        ("night", "23:00-06:00", 23, 29),
    ],
    ids=["morning", "day", "evening", "night"],
)
async def test_a_part_of_the_day_is_a_window_of_local_hours(
    client: WeatherClient,
    open_meteo: respx.MockRouter,
    part: str,
    span: str,
    lowest: int,
    highest: int,
) -> None:
    # The temperature counts the hours from tomorrow's midnight, past the next midnight
    hours = {f"2026-10-12T{hour:02d}:00": {"temperature_2m": float(hour)} for hour in range(24)}
    hours |= {f"2026-10-13T{hour:02d}:00": {"temperature_2m": 24.0 + hour} for hour in range(24)}
    forecast = await forecast_of(client, open_meteo, forecast_body(hours=hours))

    window = summarize(forecast, TOMORROW, part, NOW)

    assert (window["part"], window["hours"], window["temperatureC"]) == (
        part,
        span,
        {"min": lowest, "max": highest},
    )


async def test_the_hours_already_past_are_left_out_of_today(
    client: WeatherClient, open_meteo: respx.MockRouter
) -> None:
    # NOW is 12:30 in Riga
    forecast = await forecast_of(client, open_meteo, forecast_body())

    assert summarize(forecast, FIRST_DAY, None, NOW)["hours"] == "12:00-22:00"
    assert summarize(forecast, FIRST_DAY, "day", NOW)["hours"] == "12:00-18:00"
    with pytest.raises(WeatherError) as error:
        summarize(forecast, FIRST_DAY, "morning", NOW)
    assert str(error.value) == "The morning of 2026-10-11 has passed."


async def test_the_current_hour_is_the_locations_own(
    client: WeatherClient, open_meteo: respx.MockRouter
) -> None:
    # NOW is 09:30 in London, where the morning is still on
    body = forecast_body(timezone="Europe/London", utc_offset_seconds=0)
    forecast = await forecast_of(client, open_meteo, body)

    assert summarize(forecast, FIRST_DAY, "morning", NOW)["hours"] == "09:00-12:00"


async def test_a_day_outside_the_forecast_is_an_error(
    client: WeatherClient, open_meteo: respx.MockRouter
) -> None:
    forecast = await forecast_of(client, open_meteo, forecast_body())

    for day in (date(2026, 10, 10), date(2026, 10, 27)):
        with pytest.raises(WeatherError) as error:
            summarize(forecast, day, None, NOW)
        assert str(error.value) == (
            f"No forecast for {day}: the forecast covers 2026-10-11 to 2026-10-26."
        )


async def test_the_far_end_without_data_is_an_error_and_a_window_ends_where_the_data_does(
    client: WeatherClient, open_meteo: respx.MockRouter
) -> None:
    forecast = await forecast_of(client, open_meteo, forecast_body(null_from="2026-10-26T04:00"))

    with pytest.raises(WeatherError) as error:
        summarize(forecast, date(2026, 10, 26), None, NOW)
    assert str(error.value) == "The forecast has no data for the day of 2026-10-26 yet."
    assert summarize(forecast, date(2026, 10, 25), "night", NOW)["hours"] == "23:00-04:00"


async def test_a_value_the_provider_lacks_is_null_in_the_summary(
    client: WeatherClient, open_meteo: respx.MockRouter
) -> None:
    missing = {
        "apparent_temperature": None,
        "precipitation_probability": None,
        "weather_code": None,
    }
    hours = {f"2026-10-12T{hour:02d}:00": missing for hour in range(12, 18)}
    forecast = await forecast_of(client, open_meteo, forecast_body(hours=hours))

    window = summarize(forecast, TOMORROW, "day", NOW)

    assert (window["feelsLikeC"], window["precipitationProbabilityMax"], window["weather"]) == (
        None,
        None,
        None,
    )
    assert (window["temperatureC"], window["windGustMaxKmh"]) == ({"min": 10, "max": 10}, 20)


async def test_an_undocumented_weather_code_is_named_by_its_number(
    client: WeatherClient, open_meteo: respx.MockRouter
) -> None:
    hours = {"2026-10-12T13:00": {"weather_code": 42}}
    forecast = await forecast_of(client, open_meteo, forecast_body(hours=hours))

    assert summarize(forecast, TOMORROW, "day", NOW)["weather"] == "weather code 42"
