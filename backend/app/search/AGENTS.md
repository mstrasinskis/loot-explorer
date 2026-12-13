# AGENTS.md — backend/app/search

The code map of `app/search/`. [backend/AGENTS.md](../../AGENTS.md) holds the backend's commands and rules, and this file never repeats them.

## Code map

- `template.py`: `render()`, the text of an item's embedding, with `TEMPLATE_VERSION` and `text_hash()`. Raise the version with every change to the text, a category label's included.
- `vectors.py`: the items' vectors, stored in their rows as 8-bit integers. `read_item_embeddings()` and `read_function_embeddings()` read an account's vectors of one model as `AccountVectors`, which the searches compare in numpy. Vectors of another model are stale. A zero vector's distance is NaN, which `distance_key()` sorts last.
- `index.py`: the items' embeddings: `drop_stale_vectors()` in the save, `embed_item()` in its background task, and `embed_account()` in the backfill and the seed. Every writer compares the text hashes under the write lock before it writes, so that a save cannot change the item in between.
- `functions.py`: the functions' embeddings. `embed_item_functions()` commits before and after its request, and stores under the write lock, so that a function deleted meanwhile gets none. `embed_functions()`, the save's background task, only logs a failure.
- `backfill.py`: the command, for one account by its name or for every account, which the image's start runs over every account.
- `replacements.py`: `find_pairs()`, the pairs of items with a function each that reach the caller's threshold ([ADR-0036](../../../docs/adr/0036-decluttering-in-the-chat.md)). A `Pair`'s first item is the one whose ID sorts first. It works in blocks of rows, to bound a large catalog's memory. Similarity proposes a pair and proves nothing.
- `catalog.py`: `search_catalog()`, which has no endpoint, over `rank_catalog()`, which the vectors eval reads too.
- `duplicates.py`: `find_duplicates()` with `DUPLICATE_THRESHOLD`. A test fails when `TEMPLATE_VERSION` changes, until the threshold is calibrated again.
- `router.py`: `POST /api/items/duplicates`. It records the usage after its queries, because a record that fails leaves the session unusable, and gives it in its answer, which the capture review adds to what the capture cost.
