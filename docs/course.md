# Course deliverables

Loot Explorer is also the author's course project. The current sprint's lab is its first deliverable. The next sprint improves it, and it then becomes the final course project. This file restates the course requirements in our own words, maps them to the plan and records deliberate deviations.

Update it when a sprint's requirements arrive or change.

## Current sprint

**Deadline:** 2026-10-01, set by the author on 2026-09-24 (D0 in the [roadmap](roadmap.md)).

**Scope:**

- The deliverable needs Stages 1, 3a, 4 and 5, including the Stage 4 duplicate check, and the Stage 6 documentation listed under Assessment below.
- Stage 2 is not needed for it. Its simple eval on two synthetic photos ran in parallel with 3a and was done on 2026-09-24.
- Stage 6 was done on 2026-09-28: the regression checks, the user journey review, the documentation and the fresh-clone check. Stage 3b, account deletion, was done the same day, without the daily limit, which waits in the [backlog](backlog.md#a-daily-limit-per-account).

The course requires neither LangGraph nor a deployment. [ADR-0005](adr/0005-langchain-without-langgraph.md) therefore stands, and Stage 6 made no deployment. Stage 7 prepared one on 2026-09-28, on Render and Supabase, because the author wanted it. The deliverable does not depend on it, and going live waits for the gates in [debt.md](debt.md).

### Required

| Requirement | Where | How |
|-------------|-------|-----|
| RAG over a domain knowledge base, with chunking and embedding similarity search | [Stage 4](plans/stage-4-search.md), sections 4.4–4.5 | A library of advice on belongings, written for the repository and chunked by Markdown section. Hybrid search over it. The catalog is searched by vector alone. |
| At least three domain tools | [Stage 5](plans/stage-5-assistant.md) | `search_catalog`, `list_catalog`, `search_knowledge_base` and `summarize_catalog`. All four read the catalog or the knowledge base, so the assistant needs no external service besides OpenRouter. Further tools are decided once these work. |
| A focused domain, with domain prompts and answers | Stages 1 and 5 | The recognition prompt, and the assistant's system prompt and structured answer. The prompt keeps the assistant to the user's items and their care. |
| Security that fits the domain | Stages 1, 3 and 5 | The server-held key ([ADR-0002](adr/0002-recognition-on-backend.md)), token accounts with per-account scoping and account deletion ([ADR-0006](adr/0006-token-accounts.md)), read-only tools, prompt-injection rules and the grounding check |
| LangChain with OpenRouter | Stages 4 and 5 | `ChatOpenRouter` ([ADR-0005](adr/0005-langchain-without-langgraph.md)). Recognition stays a direct `httpx` call. |
| Error handling and input validation | Stages 1, 4 and 5 | Error mapping, explicit tool errors, call limits, Pydantic, conversation caps |
| A web UI that shows sources, tool results and progress for long operations | [Stage 5](plans/stage-5-assistant.md), UI | The chat, the React frontend's home page. It replaces the search bar, which left on 2026-09-27. |

### Deviations

Decided by the author on 2026-09-23:

- **UI framework:** the course names Streamlit or Next.js. The project keeps its React frontend.
- **SDK:** the course mentions an OpenAI-compatible SDK. `ChatOpenRouter` uses OpenRouter's own SDK. The wording is treated as non-binding.
- **Multi-model support**, an optional task, is not offered. Each purpose has one configured model ([ADR-0003](adr/0003-single-recognition-model.md)).
- **Multi-language support**, an optional task, is not planned. The catalog and the knowledge base are English only.

### Optional tasks

Top marks need at least two medium and one hard optional task. The plan already contains these candidates:

- **Medium:**
  - user accounts and personalization: the Stage 3a token accounts, done
  - token usage and cost, done: each billed call writes a usage record, and Settings shows the total and average tokens and cost. Stage 3a records recognition, Stage 4 the embeddings, and Stage 5 the assistant's calls.
  - rate limiting and key management: the key that only the backend holds, with its prepaid balance as the hard cap ([ADR-0002](adr/0002-recognition-on-backend.md)). The daily limit per account left Stage 3b on 2026-09-28 for the [backlog](backlog.md#a-daily-limit-per-account), so the rate-limiting half is not done.
- **Hard:**
  - hybrid search: Stage 4, done, over the knowledge base. The catalog's own full-text channel left on 2026-09-27, because the eval showed that it changed no score.
  - RAG evaluation: the Stage 4 eval, done. Its comparison of retrieval and chunking settings may also count as A/B testing of RAG strategies.

### Assessment

The review covers:

- understanding of RAG, tool calling, code organization, error scenarios and edge cases
- a working chat with a relevant knowledge base and security
- reflection on known problems and possible improvements

The sprint deliverable therefore needs some Stage 6 documentation early: the architecture overview, the eval results and the known limitations. It also needs a short explanation of the RAG pipeline, the tools and the error scenarios.

Where each item is answered, since Stage 6:

| Review item | Where |
|-------------|-------|
| Understanding of RAG | [architecture.md](architecture.md#knowledge-base-rag): the library, the chunking, the ingestion, the store and the hybrid search, with the [Stage 4](plans/stage-4-search.md) eval that chose the settings |
| Tool calling | [architecture.md](architecture.md#assistant): the agent, the system prompt as the router, the four tools and the grounding check |
| Code organization | [architecture.md](architecture.md#components), and the code maps in [backend/AGENTS.md](../backend/AGENTS.md) and [frontend/AGENTS.md](../frontend/AGENTS.md) |
| Error scenarios and edge cases | [architecture.md](architecture.md#error-scenarios), and the failures in the [demo script](demo.md) |
| A working chat with a relevant knowledge base and security | [demo.md](demo.md), the [Stage 5](plans/stage-5-assistant.md) outcome, and [architecture.md](architecture.md#security) |
| Quality results | [architecture.md](architecture.md#evaluation-and-checks): the search eval, the assistant checks and the Stage 6 regression checks, with the results folders under `backend/evals/` |
| Reflection on known problems and possible improvements | [architecture.md](architecture.md#known-limits-and-possible-improvements), [debt.md](debt.md) and [backlog.md](backlog.md) |
