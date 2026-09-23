# Stage 5 — Assistant with tools (LangChain agent)

**Status:** Proposal · **Depends on:** Stage 4; D0, D5 in the [roadmap](../roadmap.md) · **Decisions:** [ADR-0005](../adr/0005-langchain-without-langgraph.md)

## Goal

Build one useful assistant scenario that combines catalog retrieval with outside information. The proposed scenario: suggest clothing from the user's catalog for today's weather.

The assistant is a LangChain tool-calling agent. The application does not use LangGraph directly ([ADR-0005](../adr/0005-langchain-without-langgraph.md)).

## Scope

- **Agent:** `langchain.agents.create_agent` with
  - the chat model configured in Stage 4 (`ChatOpenRouter`)
  - a system prompt that allows recommending only items the tools returned
  - a `response_format` Pydantic model with the reply text, the recommended item IDs and an optional clarifying question
  - `ModelCallLimitMiddleware` and `ToolCallLimitMiddleware` with per-run limits, so that one request cannot loop
- **Tools:**
  - `search_catalog` is the Stage 4 retriever, limited to clothing, footwear and accessories. It returns item IDs with short summaries.
  - `get_weather` returns today's forecast from Open-Meteo (D5; ADR required). It takes coordinates, or a city name that Open-Meteo's geocoding resolves. No API key is needed.
  - Each tool catches its own timeouts and HTTP errors and returns an explicit error result, so the model cannot mistake a failure for data.
- **Clarification** is an ordinary turn. When the request is ambiguous or the location is missing, the structured response carries a question. The user's answer arrives as the next message.
- **Location** is requested only when needed. It is either the browser's geolocation, after the user grants permission, or a city the user types.
- **API:** `POST /api/assistant/messages`.
  - The request carries the conversation so far and an optional location. The conversation is a list of user and assistant text turns, with caps on their number and length.
  - The response carries the reply, the item IDs, the optional question and usage.
  - The server keeps no threads and no checkpointer. Streaming is optional.
- **Grounding check:** after the agent finishes, the backend keeps only item IDs that meet both conditions:
  - `search_catalog` returned them during this request.
  - They belong to the requesting account.

  It logs every ID it drops.
- **Failure handling:**
  - No matching items: say so.
  - Weather unavailable: ask for a location, or give a clearly labelled weather-agnostic suggestion.
  - A call limit is reached: return an error code, not a partial recommendation.
  - A tool error never turns into invented data.
- **Usage:** the response's usage sums the tokens and OpenRouter's reported cost over every model call in the request.
- **Testability:**
  - `search_catalog` runs against the seed catalog. `get_weather` uses recorded Open-Meteo responses served with `respx`.
  - A scripted fake replaces the chat model, so agent paths are deterministic. `GenericFakeChatModel` from `langchain-core` does not support `bind_tools`, so the fake is a small subclass that accepts tools and replays scripted tool calls.
  - Tests assert on the tool-call sequence in the messages the agent returns. The backend logs each tool call's name, status and duration.
- **Course check (D0):** confirm which LangChain agent features the course expects before finalizing the demonstration.

## Acceptance criteria

- Recommendations reference only real items from the user's catalog. A test shows that an invented item ID is dropped.
- Tool calls are visible in tests and in a reproducible demo.
- Incomplete input leads to a clarifying question, and failed tools are reported rather than hidden.
- No backend module imports `langgraph`, and the Ruff rule that enforces this passes.
- The demo runs from `backend/` with seed data and mocked external tools.
