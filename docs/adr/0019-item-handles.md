# ADR-0019: The models name an item by its handle

**Status:** Accepted · 2026-10-12

## Context

- The assistant's tools return the items they found, and the reply cites the ones it names in `item_ids`, which the grounding check keeps only when a tool returned them in the request ([architecture.md](../architecture.md#grounding-check)). A decluttering session's turn names its candidates and their substitutes the same way, and its two write tools take the item to write to ([architecture.md](../architecture.md#session)). The models read and wrote the items' UUIDs.
- A UUID is 36 characters with no redundancy, and a chat model copies it imperfectly. Both runs of the assistant checks of 2026-10-11 lost the planted item of the injection case to a miscopied UUID, one wrong digit in the first run and two in the second ([architecture.md](../architecture.md#assistant-checks)): the reply named the item, the check found no item with the ID and dropped the citation. A write tool refuses such an ID, and the session's check drops such a candidate. The long outputs are the exposed ones: a reply that cites five items copies 180 characters of IDs.
- The alternatives:
  - **Numbers per request,** 1 to N in the order the tools returned the items, as the discovery numbers its input: short, but an item's number changes between tools and turns, and a stale number names another item.
  - **Persistent numbers,** one per item in the account, in the order of creation: short and stable, but a miscopy of one digit names another item of the account, and nothing tells.
  - **Persistent numbers with a check character:** the number and a letter computed from its digits, so that a changed digit or two swapped digits change the letter, and the check rejects the text instead of mapping it to another item.
  - **Names:** not unique, and the model's to spell.
  - **The UUIDs,** with a prompt that asks for care, which the prompt already did.

## Decision

- **Every item has a number in its account:** `items.number`, from the account's counter `accounts.last_item_number`, which a creation increments under the account's row lock. A replace keeps the number, a deletion leaves a gap, and nothing reuses a number. The seed's items get 1 to 66 in the seed's order. The migration numbers the existing rows by their creation time and sets each account's counter.
- **The models see a handle:** the number and a check letter, such as `23K`, which `backend/app/catalog/handles.py` makes and parses. The letter is one of `BCDFGHJKMNPQRSTVWXZ`, nineteen letters without vowels, so that a handle spells no word, and without `L`, which reads as `1`. Its index is the sum of the digits, each weighted by its position from the right, modulo 19, so every change of one digit and every swap of two neighbours changes the letter. The parser takes the handle in either case, with spaces around it, and nothing else: no leading zero, no UUID.
- **The assistant's tools name every item by its handle,** its container included, `list_catalog` takes a container by its handle, and the reply cites handles. The trace maps the handles of the request back to the items, and the grounding check keeps a cited handle only when the trace holds it. A text that fails its check letter is dropped like one that no tool returned.
- **A decluttering session names every item by its handle:** in the prompt's group, the rest of the catalog, the notes about the person and the active trials, in the turn's candidates and substitutes, in the arguments of the two write tools, and in the turns that the history replays. The tools refuse a text that is no handle, one that fails its check letter, and the handle of no item of the catalog they were shown.
- **The API keeps the UUIDs.** No route returns a number or a handle, and the frontend knows nothing of them. The discovery keeps its numbers per run, which name the items of one call and never leave it. A knowledge-base chunk keeps its UUIDv5 as its citation: its ID is its content's, and the assistant checks lost no chunk to a miscopy.

## Consequences

- **Shorter outputs and fewer lost citations:** a handle is two to five characters for a catalog of thousands, against 36, and a model copies a short code more reliably than a UUID.
- **A miscopy is caught, not misrouted:** one changed digit or one swap fails the letter, and the check drops the text. A miscopy that passes the letter, two digits changed at once, or a handle remembered from another turn, names another item of the account. The assistant's check keeps it only when a tool returned that item in the request, and the session's only when the catalog holds it. The assistant checks' judge counts a cited handle in the reply text as a leaked ID.
- **The numbers have gaps:** a deletion and a lost race leave one, and the counter never goes back, so a handle names one item for the account's life.
- **A schema migration with a fill:** the existing rows get their numbers inside the migration, by creation time, because the column is required. The catalogs stay instead of being recreated.
- **The seed's order is part of its contract:** the evals' handles come from the items' positions in `items.json`, as the seed command numbers them.
- **The eval cases did not change:** they name items by seed ID, and the judge maps a case's item argument to its handle through the trace.
