# AGENTS.md — backend/app/decluttering

The code map of `app/decluttering/`. [backend/AGENTS.md](../../AGENTS.md) holds the backend's commands and rules, and this file never repeats them.

## Code map

- `app/decluttering/`: the search for the things that could replace each other, which the assistant's tool `find_replaceable` runs ([ADR-0036](../../../docs/adr/0036-decluttering-in-the-chat.md), [docs/architecture.md](../../../docs/architecture.md#decluttering)). The functions' vectors propose pairs, the chat model judges each pair, and the code forms the groups. There is no route: the assistant's answer carries what the search found.
- `rendering.py`: the items and the person as the prompts read them. The Before you buy prompt shares `CatalogNote`, `frequency_phrase()` and `render_person()`.
- `catalog.py`: `read_catalog()`, the items with their notes and functions, and the notes about the person.
- `judgment.py`: the judge, `judge()`, under `JUDGE_TUNINGS`, each a `JudgeTuning` with a version.
  - The judge reads each item by its handle, without its mark: a mark changes what the search offers, not the verdict.
  - A stored verdict stands while its `input_hash()` fits: what the judge reads of the pair, the model, and the tuning's version and effort. The notes about the person stay out of the hash, so that a new note retires no verdict.
- `verdicts.py`: the table `pair_verdicts`. `read_verdicts()` counts a row of another shape as a pair not judged. `store_verdicts()` writes under the write lock, and skips a pair whose item was deleted meanwhile.
- `groups.py`: `form_groups()`. The code forms the groups, never a model. A judged pair of which an item could go is a link, and a loved item never goes. Items join a group only when every two of them are linked, so an item stands in one group at most, and a chain of look-alikes is no group.
- `search.py`: `find_replaceable()`, the search.
  - It reads the catalog, the vectors and the stored verdicts in one session, closed before the first model call.
  - `candidate_pairs()` takes the pairs of `find_pairs()` at `FUNCTION_MATCH_THRESHOLD`, without the items in question and without the pairs of two loved items.
  - The judge reads the pairs without a fitting stored verdict, up to `MAX_PAIRS_PER_SEARCH`, in rounds of `CONCURRENT_CALLS` calls, within `SEARCH_TIMEOUT_SECONDS`. Each round's verdicts are stored as it ends, in a transaction of their own, also when the time limit or a cancellation ended it.
  - A round whose every call failed ends the judging. The search raises only when no call judged a pair.
  - `on_progress` and `on_billed` get the progress and the cost after each call, a failed call's cost too.
