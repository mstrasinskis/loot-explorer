# ADR-0009: Open-Meteo for weather

**Status:** Retired · 2026-09-27, never implemented. Accepted on 2026-09-24.

This ADR settled D5 from the [roadmap](../roadmap.md).

*(Retired on 2026-09-27: the author took the weather scenario out of the [Stage 5](../roadmap.md#stages) plan, and `summarize_catalog`, a catalog statistics tool, took the place of `get_weather`. Nothing ever called Open-Meteo, so nothing had to be removed. A weather tool would need a new ADR, because every new external service needs one. The text below is kept as decided.)*

## Context

The Stage 5 assistant has a `get_weather` tool, so that it can suggest clothing for today's weather. Every new external service needs an ADR.

The requirements are:

- a daily forecast for a location
- geocoding, so the user can type a city instead of sharing coordinates
- no cost for this non-commercial project
- preferably no API key, so there is no further secret to manage

Open-Meteo's free API meets them. It needs no key and has a geocoding API. As checked on 2026-09-24, its terms say:

- The free API is for non-commercial use only. Commercial use needs a paid plan, which comes with an API key and a separate endpoint.
- The free API allows 600 calls per minute, 5,000 per hour, 10,000 per day and 300,000 per month, with no uptime guarantee.
- The data is licensed under CC BY 4.0, so apps that show it must credit Open-Meteo.
- Open-Meteo logs IP addresses and the requested coordinates, and deletes those logs after 90 days.

## Decision

- **The backend** calls Open-Meteo's forecast and geocoding APIs over HTTPS, with no API key. The browser never calls Open-Meteo, because the frontend talks only to our API.
- **Location:**
  - `get_weather` takes coordinates or a city name.
  - Coordinates are rounded to two decimal places, about 1 km, before they leave the backend. A forecast needs no finer position.
  - The location is neither stored nor logged.
- **Attribution:** wherever the chat shows weather data, it credits Open-Meteo.
- **Failures:** timeouts, HTTP errors and exceeded limits become an explicit tool error, never invented weather ([Stage 5](../roadmap.md#stages)).
- **Tests** use recorded Open-Meteo responses served with `respx`, so they need no network.

## Consequences

- There is no key to protect, and the tool costs nothing.
- **Commercial use of Loot Explorer is blocked** until the weather source changes: a paid Open-Meteo plan, a self-hosted Open-Meteo server (AGPLv3) or another provider. The debt register tracked this until the ADR was retired.
- Open-Meteo sees our server's IP address and an approximate location. The privacy terms (D3) must list it as a third party that receives data.
- The free API gives no uptime guarantee, so the assistant must cope without weather, as the Stage 5 failure handling already requires.
