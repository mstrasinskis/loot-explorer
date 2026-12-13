# AGENTS.md — backend/app/before_you_buy

The code map of `app/before_you_buy/`. [backend/AGENTS.md](../../AGENTS.md) holds the backend's commands and rules, and this file never repeats them.

## Code map

- `app/before_you_buy/`: Before you buy, a talk about a purchase before it happens: the recognition of the things in a photo that one could buy, and the sessions. A session is a chat with an agent on one thing, which tries to talk the person out of it unless they give a good reason. Its tools only read.
- `thing.py`: `BeforeYouBuyThing` and its input, the thing with an item's fields. It stands apart from the sessions because the assistant's answer offers a thing too.
- `schemas.py`: the API's turns, sessions and bodies, with `decode_photo()` for the thing's crop.
- `prompt.py`: `BEFORE_YOU_BUY_TUNINGS` and `build_session_prompt()`, with the items near the thing by their handles. `cost_per_use()` reckons as the frontend does.
- `agent.py`: `run_turn()`, one turn with three of the assistant's tools, `search_catalog`, `list_catalog` and `search_knowledge_base`, billed as `before_you_buy`. `StopWhenClientLeft` ends it before a model call once the client has left, with `ClientLeft`, and lets the call under way end, so that what it billed is noted. `ground()` keeps only the handles that the trace knows, and drops the question of a turn whose reply already ends in one, which the session would show twice. `BeforeYouBuyModelDep` gives the model of the account's mode.
- `sessions.py`: the sessions, with their thing, thumbnail and turns.
  - `find_similar()` embeds the thing as the duplicate check embeds an unsaved item, and takes its nearest items with no threshold.
  - `new_session()` makes a session that is not in the database until its opening turn adds it.
  - `run_session_turn()` reads what the prompt needs, commits, gives the trace the items' handles, and runs the turn.
  - `append_turn()` adds a new session with its turn, or reads a stored one again under the write lock first, so that two turns at once are both kept.
- `router.py`: `POST /api/before-you-buy/recognize`, the recognition with a prompt and an output schema of its own, without the capture's quantity, so that each thing counts one; `POST /api/before-you-buy/sessions`, 201 after the opening turn; `GET /api/before-you-buy/sessions/{id}`; `POST …/{id}/messages`, one turn; and `POST …/{id}/close`, 204, which keeps the first outcome. There is no list of the sessions.
  - A failed turn stores nothing: a failed opening turn leaves no session.
  - A turn watches its client through `watching_the_client()`: one that leaves ends the turn before its next model call, and the request records what it billed, stores nothing and gets 499.
  - A closed session refuses a message with 400 `invalid_request`, field code `session_closed`.
  - A request records what it billed, a failed one too, and stores the sum with the turn.
