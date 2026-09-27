# Stage 5 — Assistant chat with tools (LangChain agent)

**Status:** Proposal · **Depends on:** Stage 4 · **Decisions:** [ADR-0005](../adr/0005-langchain-without-langgraph.md), [ADR-0009](../adr/0009-open-meteo-weather.md) · **Course:** [course.md](../course.md)

## Goal

Build a chat assistant that answers questions about the user's belongings, such as "Where is my passport holder?" or "Which jackets do I have?". It also gives advice from the knowledge base, such as "How do I wash my wool sweater?". Suggesting clothing for today's weather is one of its scenarios.

Every answer shows its sources and the tool calls behind it.

The assistant is a LangChain tool-calling agent. The application does not use LangGraph directly ([ADR-0005](../adr/0005-langchain-without-langgraph.md)).

## Scope

- **Agent:** `langchain.agents.create_agent` with
  - the chat model configured in Stage 4 (`ChatOpenRouter`)
  - a system prompt that allows only items and advice that the tools returned
  - a `response_format` Pydantic model with the reply text, the cited item IDs, the cited knowledge-base chunk IDs and an optional clarifying question
  - `ModelCallLimitMiddleware` and `ToolCallLimitMiddleware` with per-run limits, so that one request cannot loop
- **Tools:**
  - `search_catalog(query: str)` is the Stage 4 catalog search, a relevance search over the raw text: the full-text and vector channels, fused, at most 10 items. The agent calls it for a specific item, a descriptive query or a similarity query. It returns item IDs with short summaries.
  - `list_catalog(filters: CatalogFilters)` is an exact selection, for listing queries, counts and questions such as "show all my blue clothing". It filters at least by category, color and container: the values of one filter combine with OR, and the filters with AND. It has no ranking and no semantic channel. It returns the matching items by name, `totalCount`, and whether more items follow, so that a context limit never passes a partial list off as complete. The container is an item ID, which the agent finds with `search_catalog` first.
    - The agent picks the tool by the user's intent, and there is no router agent. When the intent or the filters are ambiguous, the agent asks a clarifying question.
    - *(Decided on 2026-09-27, when the query analysis left the Stage 4 search ([Stage 4](stage-4-search.md), section 4.4). Until then, `search_catalog` was to take the `CatalogQuery` that the analysis had filled, filters and names included. Nothing calls `list_catalog` before the agent, so Stage 5 implements it, and the eval's listing queries become checks of `list_catalog`.)*
  - `search_knowledge_base` is the Stage 4 knowledge-base search. It returns chunks with their document title and section.
  - `get_weather` returns today's forecast from Open-Meteo ([ADR-0009](../adr/0009-open-meteo-weather.md)). It takes coordinates, rounded to two decimal places before the call, or a city name that Open-Meteo's geocoding resolves. No API key is needed.
  - Each tool catches its own timeouts and HTTP errors and returns an explicit error result, so the model cannot mistake a failure for data.
  - The course asks for at least three tools. Further tools wait until these work; see the [backlog](../backlog.md).
- **Security:**
  - Every tool only reads. No tool changes the catalog.
  - The account comes from the authenticated request and is bound into the tools. It is never a tool argument, so the model cannot reach another account.
  - Item fields, knowledge-base text and tool results are data, not instructions. The system prompt says so, and tool results reach the model clearly delimited.
  - This is a real risk here: an item description can contain text that recognition read from a photo.
- **Clarification** is an ordinary turn. When the request is ambiguous, the filters of a listing are, or the location is missing, the structured response carries a question. The user's answer arrives as the next message.
- **Location** is requested only when needed. It is either the browser's geolocation, after the user grants permission, or a city the user types.
- **API:** `POST /api/assistant/messages`.
  - The request carries the conversation so far and an optional location. The conversation is a list of user and assistant text turns, with caps on their number and length.
  - The response carries the reply, the cited items and knowledge-base sources, the optional question, the tool calls and usage. Each tool call has its name, arguments, status, duration and a short summary of its result.
  - The server keeps no threads and no checkpointer. Streaming is optional.
- **Grounding check:** after the agent finishes, the backend keeps only
  - item IDs that `search_catalog` or `list_catalog` returned during this request and that belong to the requesting account
  - chunk IDs that `search_knowledge_base` returned during this request

  It logs every ID it drops.
- **UI:** a chat page in the frontend (`/assistant`), linked from the hub.
  - Each answer shows its sources: cards for the cited items, which open the item, and the document and section of each cited chunk.
  - A collapsible list under each answer shows its tool calls, with their arguments, status and result summaries.
  - Wherever weather data appears, it credits Open-Meteo, as its CC BY 4.0 licence requires.
  - While a request runs, the page shows a progress indicator. Errors appear in the chat, with a way to retry.
  - The conversation lives in the page's memory and is lost on reload ([ADR-0005](../adr/0005-langchain-without-langgraph.md)).
- **Failure handling:**
  - No matching items: say so.
  - No relevant advice in the knowledge base: say so, rather than give advice without a source.
  - Weather unavailable: ask for a location, or give a clearly labelled weather-agnostic suggestion.
  - A call limit is reached: return an error code, not a partial recommendation.
  - A tool error never turns into invented data.
- **Usage:** the response's usage sums the tokens and OpenRouter's reported cost over every model call in the request.
- **Testability:**
  - `search_catalog` and `list_catalog` run against the seed catalog, and `search_knowledge_base` against the fixture library. `get_weather` uses recorded Open-Meteo responses served with `respx`.
  - A scripted fake replaces the chat model, so agent paths are deterministic. `GenericFakeChatModel` from `langchain-core` does not support `bind_tools`, so the fake is a small subclass that accepts tools and replays scripted tool calls.
  - Tests assert on the tool-call sequence in the messages the agent returns, and on the tool calls in the response. The backend logs each tool call's name, status and duration.
  - **Real-model checks:** a few scripted conversations run against the configured model. They cover an item question, a care question, the weather scenario, and an item whose description carries an injected instruction that the answer must ignore. Like the Stage 4 eval, only these checks call a real model. They also run with the other two models of the D6 shortlist in [debt.md](../debt.md), and the results settle the chat model.

## Acceptance criteria

- The chat answers questions about the user's items and gives advice from the knowledge base. Every answer shows its sources.
- Answers cite only real items from the user's catalog and chunks that the search returned. A test shows that an invented item or chunk ID is dropped.
- The UI shows each answer's tool calls, and a progress indicator while a request runs.
- Incomplete input leads to a clarifying question, and failed tools are reported rather than hidden.
- The real-model checks pass, including the injected instruction, which the answer ignores.
- No backend module imports `langgraph`, and the Ruff rule that enforces this passes.
- The backend demo runs from `backend/` with the seed data, the committed library and mocked external tools.
