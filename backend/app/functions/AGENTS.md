# AGENTS.md — backend/app/functions

The code map of `app/functions/`. [backend/AGENTS.md](../../AGENTS.md) holds the backend's commands and rules, and this file never repeats them.

## Code map

- `app/functions/`: the functions of the items, what each can do, in the item's sealed payload ([ADR-0022](../../../docs/adr/0022-item-functions.md)).
  - `prompt.py`: `functions_rule()`, the rule of the functions that the recognition prompts share, and `MAX_FUNCTIONS`, fewer than the item API allows.
  - `extraction.py`: `extract_functions()`, one direct `post()` to the chat model with a strict JSON schema, as recognition makes, under `EXTRACTION_TUNINGS`, over the item's text as `render()` makes it.
  - `refresh.py`: `refresh_functions()`. An item whose functions carry the hash of its text is current and not asked about. Any other gets the model's functions after the person's own, unless its text changed during the call, which `_read_item()` checks again under the write lock. Then the functions without a current embedding are embedded, a current item's too.
  - `router.py`: `POST /api/functions/refresh`, server-sent events as the assistant's. A missing key gets 503 `not_configured` from a dependency, because a generator route answers 200 once it runs. The calls are recorded under `functions` and `embedding`, in a failed run too.
