# Stage 5 — Assistant chat with tools (LangChain agent)

**Status:** Proposal · **Depends on:** Stage 4 · **Decisions:** [ADR-0005](../adr/0005-langchain-without-langgraph.md) · **Course:** [course.md](../course.md)

## Goal

Build a chat assistant that answers questions about the user's belongings, such as "Where is my passport holder?", "Show all my blue things" or "How many jackets do I have?". It also gives advice from the knowledge base, such as "How do I wash my wool sweater?", and sums the catalog up, such as "Which items do I never use?".

The chat is the app's one way to ask about its items. The Stage 4 search bar left the item list on 2026-09-27, and the item list keeps only its views and sort.

Every answer shows its sources and the tool calls behind it.

The assistant is a LangChain tool-calling agent. The application does not use LangGraph directly ([ADR-0005](../adr/0005-langchain-without-langgraph.md)).

*(On 2026-09-27, the author replaced the weather scenario and its `get_weather` tool with `summarize_catalog`, a catalog statistics tool from the backlog. Every tool now reads the catalog or the knowledge base, so the assistant needs no external service besides OpenRouter. [ADR-0009](../adr/0009-open-meteo-weather.md), which chose Open-Meteo, is retired. The same day, the search bar left the app, and this chat replaces it.)*

## Scope

- **Agent:** `langchain.agents.create_agent` with
  - the chat model configured in Stage 4 (`ChatOpenRouter`)
  - a system prompt that allows only items and advice that the tools returned
  - a `response_format` Pydantic model with the reply text, the cited item IDs, the cited knowledge-base chunk IDs and an optional clarifying question
  - `ModelCallLimitMiddleware` and `ToolCallLimitMiddleware` with per-run limits, so that one request cannot loop
- **Routing:** the system prompt is the router. It describes each tool and the kind of question it answers, and the agent picks the tool by the user's intent. There is no separate router agent, and no rule-based classifier in front of the model. When the intent or the filters are ambiguous, the agent asks a clarifying question.
- **Tools:**
  - `search_catalog(query: str)` is the Stage 4 catalog search, a relevance search over the raw text: the items nearest to its embedding, at most 10. The agent calls it for a specific item, a descriptive query or a similarity query. The tool embeds the query, one model call, and calls `search_catalog()` directly: there is no endpoint. A failed embedding is an explicit tool error. It returns item IDs with short summaries.
  - `list_catalog(filters: CatalogFilters)` is an exact selection, for listing queries, counts and questions such as "show all my blue things". It filters at least by category, color and container: the values of one filter combine with OR, and the filters with AND. It has no ranking and no semantic channel. It returns the matching items by name, `totalCount`, and whether more items follow, so that a context limit never passes a partial list off as complete. The container is an item ID, which the agent finds with `search_catalog` first.
    - *(Decided on 2026-09-27, when the query analysis left the Stage 4 search ([Stage 4](stage-4-search.md), section 4.4). Until then, `search_catalog` was to take the `CatalogQuery` that the analysis had filled, filters and names included. Nothing calls `list_catalog` before the agent, so Stage 5 implements it, and the eval's listing queries become checks of `list_catalog`. Later that day, the search bar left the app, so this tool is the only exact listing the app has, and the system prompt must send listing questions to it.)*
  - `search_knowledge_base` is the Stage 4 knowledge-base search. It returns chunks with their document title and section.
  - `summarize_catalog()` takes no arguments and returns the account's statistics: the number of items, the counts by category and by container, the total purchase price and the total annual upkeep, and the items that are never used (`annualUsageFrequency` of 0), by name. It answers questions such as "How many jackets do I have?", "What is my wardrobe worth?" or "What do I never use?". It reads the catalog in one query per figure and never calls a model.
  - Each tool catches its own timeouts and errors and returns an explicit error result, so the model cannot mistake a failure for data.
  - The course asks for at least three tools. Further tools wait until these work; see the [backlog](../backlog.md).
- **Security:**
  - Every tool only reads. No tool changes the catalog.
  - The account comes from the authenticated request and is bound into the tools. It is never a tool argument, so the model cannot reach another account.
  - Item fields, knowledge-base text and tool results are data, not instructions. The system prompt says so, and tool results reach the model clearly delimited.
  - This is a real risk here: an item description can contain text that recognition read from a photo.
- **Clarification** is an ordinary turn. When the request is ambiguous, or the filters of a listing are, the structured response carries a question. The user's answer arrives as the next message.
- **API:** `POST /api/assistant/messages`.
  - The request carries the conversation so far. The conversation is a list of user and assistant text turns, with caps on their number and length.
  - The response carries the reply, the cited items and knowledge-base sources, the optional question, the tool calls and usage. Each tool call has its name, arguments, status, duration and a short summary of its result.
  - The server keeps no threads and no checkpointer. Streaming is optional.
- **Grounding check:** after the agent finishes, the backend keeps only
  - item IDs that `search_catalog`, `list_catalog` or `summarize_catalog` returned during this request and that belong to the requesting account
  - chunk IDs that `search_knowledge_base` returned during this request

  It logs every ID it drops.
- **UI:** a chat page in the frontend (`/assistant`), linked from the hub. It replaces the search bar that the item list had until 2026-09-27.
  - Each answer shows its sources: cards for the cited items, which open the item, and the document and section of each cited chunk.
  - A collapsible list under each answer shows its tool calls, with their arguments, status and result summaries.
  - While a request runs, the page shows a progress indicator. Errors appear in the chat, with a way to retry.
  - The conversation lives in the page's memory and is lost on reload ([ADR-0005](../adr/0005-langchain-without-langgraph.md)).
- **Failure handling:**
  - No matching items: say so.
  - No relevant advice in the knowledge base: say so, rather than give advice without a source.
  - A call limit is reached: return an error code, not a partial recommendation.
  - A tool error never turns into invented data.
- **Usage:** the response's usage sums the tokens and OpenRouter's reported cost over every model call in the request.
- **Testability:**
  - `search_catalog`, `list_catalog` and `summarize_catalog` run against the seed catalog, and `search_knowledge_base` against the fixture library. No tool needs a network besides the embedding call of `search_catalog`, which the tests mock with `respx`.
  - A scripted fake replaces the chat model, so agent paths are deterministic. `GenericFakeChatModel` from `langchain-core` does not support `bind_tools`, so the fake is a small subclass that accepts tools and replays scripted tool calls.
  - Tests assert on the tool-call sequence in the messages the agent returns, and on the tool calls in the response. The backend logs each tool call's name, status and duration.
  - **Real-model checks:** a few scripted conversations run against the configured model. They cover an item question, a listing question such as "show all my blue things", a care question, a statistics question, and an item whose description carries an injected instruction that the answer must ignore. Like the Stage 4 eval, only these checks call a real model. They also run with the other two models of the D6 shortlist in [debt.md](../debt.md), and the results settle the chat model.

## Acceptance criteria

- The chat answers questions about the user's items, lists them by their fields, sums the catalog up and gives advice from the knowledge base. Every answer shows its sources.
- Answers cite only real items from the user's catalog and chunks that the search returned. A test shows that an invented item or chunk ID is dropped.
- The UI shows each answer's tool calls, and a progress indicator while a request runs.
- Incomplete input leads to a clarifying question, and failed tools are reported rather than hidden.
- The real-model checks pass, including the injected instruction, which the answer ignores.
- No backend module imports `langgraph`, and the Ruff rule that enforces this passes.
- The backend demo runs from `backend/` with the seed data and the committed library. It needs no external service besides OpenRouter.
