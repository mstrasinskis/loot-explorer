# ADR-0005: LangChain for search and the assistant, with LangGraph only inside LangChain

**Status:** Accepted · 2026-09-23

*(On 2026-09-30 the author narrowed this ADR to its original idea: application code does not use LangGraph directly. The LangSmith bullet under Decision is withdrawn. Tracing and observability are not this ADR's concern. A local tracing tool, such as a console handler or a collector on the author's machine, needs no ADR. A hosted tracing service needs one, as every new external service does ([roadmap](../roadmap.md)): [ADR-0015](0015-langsmith-tracing.md) chose LangSmith the same day.)*

## Context

Stages 4 and 5 add AI features beyond recognition: natural-language search, and an assistant that combines the catalog with outside data. The draft plan used LangChain for search and LangGraph for the assistant, with an explicit graph, `interrupt` for clarification and a checkpointer for resumable threads.

The author decided that, for now, the project uses LangChain only and does not use LangGraph directly. LangGraph running inside LangChain is acceptable:

- `langchain` 1.4.2 depends on `langgraph`, and `langchain.agents.create_agent` compiles a LangGraph graph internally.
- `langchain-core` does not depend on LangGraph.

Recognition (Stage 1) is a port of the TypeScript client. Golden fixtures pin its prompt, schema and request body, and it reads the cost that OpenRouter reports. It needs no framework.

## Decision

- **LangChain:** search and the assistant use `langchain`, `langchain-core` and integration packages. The chat model is `ChatOpenRouter` from `langchain-openrouter`, so OpenRouter stays the only AI provider ([ADR-0002](0002-recognition-on-backend.md)).
- **The assistant** is a tool-calling agent built with `create_agent`.
  - A clarifying question is an ordinary conversation turn.
  - The client sends the conversation history with each request, and the server keeps no conversation state.
- **No direct LangGraph use:**
  - Application code never imports `langgraph`. That rules out `StateGraph`, `interrupt`, `Command`, checkpointers and stores.
  - A Ruff `banned-api` rule enforces the ban.
  - LangChain features that need a checkpointer are not used either. Examples are `HumanInTheLoopMiddleware` and thread-level call limits.
- **Recognition** keeps the direct `httpx` client from Stage 1.
- **LangSmith tracing stays off.** `langchain-core` depends on `langsmith`, but tracing starts only when environment variables enable it. Enabling it would send prompts and catalog data to an outside service, so it needs its own ADR. *(Withdrawn on 2026-09-30: see the note at the top.)*

## Consequences

- **No server-side conversation state:**
  - Requests grow with the conversation, so the API caps how many turns it accepts and how long they can be.
  - A conversation is lost on a page reload unless the client stores it.
- **No durable workflows:** the design has no resumable workflows and no human approval steps.
  - A new ADR must supersede this one if a later stage needs them, or if the course requires LangGraph itself (D0 in the [roadmap](../roadmap.md)).
  - The draft's LangGraph design is kept in the [backlog](../backlog.md). *(The backlog entry was deleted on 2026-09-27: durable conversations are not planned. A stage that needs them designs them anew.)*
- **Locked dependency:** `langgraph` is still installed as a dependency of `langchain`, and `uv.lock` pins it like any other package. Upgrading `langchain` can change the agent's behavior. The Stage 5 tests with a scripted fake chat model catch such changes.
- **Two OpenRouter clients:** recognition uses `httpx`, and search and the assistant use `ChatOpenRouter`. Both read the key from the same backend setting.
