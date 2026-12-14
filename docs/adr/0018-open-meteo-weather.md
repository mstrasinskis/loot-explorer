# ADR-0018: Open-Meteo is the weather provider of What to wear

**Status:** Accepted · 2026-10-11 · Updated 2026-11-20

## Context

- What to wear is a scenario of the assistant: the person asks what to wear, with an optional when and where, and the assistant picks from the catalog for the weather ([architecture.md](../architecture.md#assistant)). The assistant's four tools read the catalog and the knowledge base, and the weather is in neither, so the scenario needs a fifth tool, over a weather service.
- Every external service needs an ADR ([roadmap.md](../roadmap.md#principles)). A weather service was decided once before: ADR-0009 chose Open-Meteo on 2026-09-24, for the first plan of the assistant, and left the repository with the weather tool on 2026-09-27, before any code ([D5](../roadmap.md#resolved-decisions)). This ADR takes the decision again, for the scenario that brings the tool back.
- What the tool needs: an hourly forecast over the coming days, in the place's time zone, with the temperature as measured and as felt, the precipitation with its probability, the wind gusts and a weather code; a geocoding of a place name, so that the person can name a city; no account and no key, so that nothing new is paid for or kept secret; and terms that fit a non-commercial project.
- The alternatives:
  - **Open-Meteo:** free for non-commercial use, without a key or an account; an hourly forecast of 16 days, in the location's time zone with `timezone=auto`; a geocoding API; an error body of its own. The data is CC BY 4.0, so the app must credit Open-Meteo where it shows the weather. The limits are 600 calls a minute, 5,000 an hour, 10,000 a day and 300,000 a month, with no uptime guarantee, and its privacy policy, as read on 2026-09-24, keeps IP addresses and coordinates for 90 days.
  - **OpenWeatherMap, WeatherAPI.com and the like:** an account and a key each, a free tier with limits of its own, and one more secret to keep, with the rules of the OpenRouter key.
  - **MET Norway:** free and open, but it asks for a User-Agent that identifies the app, and it has no geocoding of its own, so a place name would need a second service.
  - **A self-hosted Open-Meteo:** the same API from a server of our own, under AGPLv3, for the day the free API's terms no longer fit.

## Decision

- **Open-Meteo is the weather provider,** called from the backend alone, as every provider is ([ADR-0002](0002-recognition-on-backend.md)). `backend/app/assistant/weather.py` is its client: the hourly forecast at a location, and the geocoding of a place name, whose first result is the place. The tool `get_weather` reads a window of the forecast, a part of a day in fixed local hours, and returns a summary that the code computes: the temperature as a range, measured and felt, the precipitation as a sum with the hours it falls in and its highest probability, the strongest gust, and the most severe weather code of the window. The model does no arithmetic on the forecast.
- **The person's location comes from the browser, rounded,** with the person's permission, and only when the question names no place. The frontend rounds the coordinates to two decimals, about a kilometre, before they leave the device, and sends them in the body of the request, never in a URL. The backend passes them to Open-Meteo and keeps nothing: the request log, the usage records and a LangSmith trace hold no coordinates. The tool reads the location from the request, never from the model's arguments, so a trace holds the tool's arguments and the forecast, in which the location is "your location" ([ADR-0015](0015-langsmith-tracing.md)). With a place in the question, the browser asks no permission, and only the place name goes out.
- **Open-Meteo joins the third parties of the privacy terms.** It receives the rounded location or the place name, with the server's IP address, and keeps them as long as its privacy policy says ([D3](../backlog.md#privacy-and-legal-terms-d3)).
- **The chat credits Open-Meteo** beside every answer that used the weather, as a source, the way it cites the knowledge base, because the data is CC BY 4.0. Such an answer opens with a line of each window that the tool read, from the same summary, which the response carries in `weather`.
- **The free API binds the app to non-commercial use.** Loot Explorer is non-commercial, a personal inventory built for its author. A commercial use would need Open-Meteo's paid plan, a self-hosted server or another provider, and a decision here again.
- **No key, no setting, no retry.** The client sends through the app's httpx client, with a timeout of its own. A failure, a timeout, an unknown place or a day beyond the forecast is an explicit error result of the tool, which the reply reports, never invented weather. The tests mock Open-Meteo with respx, on the shapes of recorded responses.

## Consequences

- **A second external data provider, beside OpenRouter,** and the backend is still the only place that calls out. The frontend never contacts Open-Meteo.
- **Open-Meteo's limits are far above the app's use:** one or two calls per question, the geocoding and the forecast.
- **No uptime guarantee.** When Open-Meteo is down, the assistant says that the weather lookup failed, and everything else works.
- **The eval cases of What to wear run on recorded responses,** so that the weather of a case never changes between runs.
- **It needs no new setting,** and the browser needs a secure context for the geolocation, HTTPS or localhost, which the author's machine has and a phone on the author's LAN over plain HTTP does not. There, the person names a place instead.
