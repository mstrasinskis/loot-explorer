# ADR-0015: LangSmith traces the agents' runs

**Status:** Accepted · 2026-09-30 · Updated 2026-10-19

## Context

- The assistant is a LangChain agent: a run is the user's question, the model's choice of a tool, the tool's call and result, and the answer, over several model calls ([architecture.md](../architecture.md#assistant)). The request log holds one line per request, with counts and an error code, and the response holds the tool calls with a one-line summary each. Neither shows what the model read and wrote at each step. Judging why a run picked a tool, or answered as it did, meant reasoning from the counts.
- Tracing had no decision of its own: [ADR-0005](0005-langchain-for-search-and-the-assistant.md) covers the framework, not observability, and every hosted tracing service needs an ADR, as any new external service does ([roadmap.md](../roadmap.md)).
- The chat model is a provisional choice, and the answer-quality eval that would settle it is open ([backlog.md](../backlog.md#provisional-chat-model-d6)). Full traces of the assistant's runs are the raw material of such an eval.
- The alternatives:
  - **LangSmith,** LangChain's own tracing service. A callback handler in `langchain-core`, `LangChainTracer`, sends every run of the agent, model call and tool call, with its inputs and outputs, and the `langsmith` package is already installed, as a dependency of `langchain-core`. The free plan holds enough traces for one developer, for two weeks, and has a region in the EU.
  - **Phoenix,** an open-source tracing server. It needs a container on the author's machine, an OpenTelemetry instrumentor, 17 new packages and a UI to keep. Nothing leaves the machine, but only the machine has it.
  - **Langfuse,** open-source too. Its cloud has a free plan in the EU, and its self-hosting needs several containers.
  - **OpenRouter's logging** records each model call at OpenRouter, never the run around it: which tool was chosen, what it returned, how the answer was built.
  - **A console or file handler** of LangChain's prints the same events on the author's machine, without a UI to read a run as a tree, and without any keeping.

## Decision

- **LangSmith traces the assistant's runs and the turns of the decluttering and Before you buy sessions,** the app's three agents, as the third-party service of the app's observability. Nothing else is traced: not recognition, that of Before you buy included, and not the decluttering assessment or the refresh of the functions, which are direct HTTP calls, not the embeddings, not the catalog search, not the knowledge-base search on its own.
- **`LANGSMITH_API_KEY` turns it on,** a backend setting read through `Settings`, as every setting is. Unset, nothing is built, nothing is sent, and no run costs anything more. `LANGSMITH_PROJECT` names the project, `loot-explorer` by default, and `LANGSMITH_ENDPOINT` the API, the EU region by default, `https://eu.api.smith.langchain.com`. The app never reads LangSmith's own environment variables, and `LANGSMITH_TRACING` stays unset, so that nothing in the process traces on its own.
- **Explicit callbacks, one tracer per run.** The lifespan builds one `langsmith.Client` for the app's lifetime, and the assistant's run, `stream_assistant()`, gets a `LangChainTracer` for the run, in the agent's config, with the run named `assistant`, as `run_turn()` of a decluttering session does, with the run named `decluttering`, and `run_turn()` of a Before you buy session, with the run named `before_you_buy`. The run's ID is the request's ID, the one in `X-Request-ID` and the request log line, so a log line finds its trace.
- **A trace holds** the system prompt, with what a prompt renders: in the assistant's run, the notes about the person, and in a decluttering or Before you buy turn, the catalog's items with their notes, functions, prices and use, the notes about the person, the active trials and the assessment of the item. It holds the conversation as the request sent it, the stored exchanges replayed before the new message, each model call's messages, tool calls and token counts, each tool's arguments and result, the item names, notes, prices and handles among them, the place name of a weather question, and the reply. It holds no photo, no OpenRouter key, which the model serializes as a placeholder, no account token and no account ID, which the tools bind in and never receive as arguments, and no coordinates, which the weather tool reads from its context and its result never repeats. The inputs are not hidden, because a trace without them answers nothing.
- **The key is a secret,** with the rules of the OpenRouter key: only in `backend/.env` or the server's environment, never in a log line, a document or a commit. The secret scan covers its format.
- **The cloud stays off.** `render.yaml` sets no LangSmith variable. A trace holds the conversation and the catalog's names, so the cloud sends traces only after the privacy decision names LangSmith among the third parties ([backlog.md](../backlog.md#privacy-and-legal-terms-d3)). Until then, tracing is for the author's machine.
- **The smoke checks trace too,** into the project `<LANGSMITH_PROJECT>-evals`, so that their requests never mix with the app's runs. The app that they serve flushes the traces at its shutdown, before the command exits.
- **A trace never fails a request.** The client sends in a background thread, and a LangSmith outage costs nothing but the trace. The lifespan flushes what is queued at shutdown, for a few seconds at most.
- **The tests never trace.** Their settings hold no key, their environment loses every `LANGSMITH_*` and `LANGCHAIN_*` variable, and the agent's tests check the wiring with a tracer of their own that records runs in memory.

## Consequences

- **A third party receives the author's conversations and catalog,** with the notes on the items, their prices, the notes about the person, the trials and the decluttering assessments, on the author's machine, whenever the key is set. It is the author's own data. LangSmith keeps a trace for 14 days on the free plan, in the EU region.
- **`langsmith` is a declared dependency,** because application code imports it, as `pgvector` is. It uses `requests` rather than httpx, so respx cannot see its calls, which is one more reason for the tests to build no client.
- **The secret scan grows a pattern,** `lsv2_(pt|sk)_[A-Za-z0-9_-]{20,}`, the shape of LangSmith's keys.
- **The chat model's cost stays in the usage records.** LangSmith prices what it recognizes, and OpenRouter's model names are not its names, so its cost figures are not the app's. The token counts in a trace are what the model reported.
- **The eval of the chat model has its material,** the traces of the assistant's runs and of the smoke checks, and D6 can draw on them.
- **A new tracing service, or tracing in the cloud, needs a decision here again.**
