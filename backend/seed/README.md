# Seed catalog

Synthetic items for a demo account and for the evals of later stages. Nothing loads them yet: step 12 of [Stage 3a](../../docs/plans/stage-3-catalog-storage.md) adds `uv run python -m app.seed`, which creates an account and loads the items through the same service functions as the API.

## Files

- **`items.json`:** 56 items, as a JSON array in the order of their IDs. Each object holds `id` and the fields of an `ItemInput` (section 3a.4 of the plan).
  - The server sets the times, and it snapshots `detected` from the input, as it does for any item created without one.
  - The format follows the plan. If the item model of step 9 differs, update this file and `tests/test_seed_data.py` with it.
- **`photos/<id>.jpg`:** photos of 8 items, cropped from the synthetic eval photos in `../evals/recognition/images/` (`demo-clothing-01.png` and `demo-many-stuff-01.png`).

## Rules

- **IDs never change.** They count up from `5eed0000-0000-4000-8000-000000000001`, and the evals name their expected items by them. A new item goes at the end with the next number. A removed item's number is never reused.
- **Normal form:** every item is already what `normalizeItem()` returns, so the server stores it unchanged. `tests/test_seed_data.py` checks this with the Python port, along with the IDs, the enums, the `storedIn` references and the photos.
- **Dates:** `purchaseDate` is noon UTC of the day, so the day stays the same in nearly every time zone. An unknown date is `-1`, as everywhere else.
- **Values** look like recognition output:
  - the enums of `app/recognition/constants.py`
  - weights at or above the prompt's minimum for the size
  - 2–5 lowercase tags without colors or synonyms
  - a `description` of one sentence and a `longDescription` of 3–6 sentences
- **Seasonal usage:** `annualUsageFrequency` is what `calcAnnualFrequencyFromSeasonal()` in `frontend/src/usageFrequencyInput.ts` returns for the months. Recompute it when you change the months.
- **Text** is original, in English and ASCII only.
- **No injected instructions:** no item carries text aimed at a model, so the demo catalog stays clean. The Stage 5 check with an injected instruction needs an item of its own.

## What the set covers

IDs are shortened to their last two digits.

| Case | Items |
|------|-------|
| Every category | at least one item each |
| Containers | 01 wardrobe, 02 shoe rack, 03 nightstand, 04 storage box, 05 drawer organizer, 06 toolbox, 07 suitcase |
| Stored in a container | 27 items. The suitcase 07 is itself in the wardrobe 01, one level of nesting. |
| Near-duplicates | 13 and 14, black T-shirts. 32 and 33, USB-C cables. |
| Presents | 12, 26, 28, 37, 40, 45 |
| Unknown purchase date | 02, 06, 17, 35, 36, 45, 48, 55, 56 |
| Approximate date ("owned for") | 04, 11, 21 |
| Never used | 35, 37, 45, 50 |
| Seasonal | 08, 10, 12, 20, 21, 24, 25, 26, 42, 46, 47, 51, 53 |
| Annual upkeep | 08, 11, 20, 38, 39, 46 |
| No `longDescription` | 35, 36, 55, 56 have `null` |
| Photos | 06, 08, 09, 12, 16, 22, 39, 54 |

Some items were written with search and assistant questions in mind:

- **Blue clothing:** 09, 15 and 16. The navy blazer 11 is the edge case.
- **Trousers:** 16, 17 and 18. Only the chinos 18 use the word "trousers", so a search for it has to find the jeans and the cargo pants by meaning.
- **Rain gear:** 08, 10, 21 and 22.
- **Warm things:** 12, 24, 25, 26 and 53.
- **"Where is my Kindle?":** 28, in the nightstand 03.
- **Care questions:** most long descriptions say how the item is cleaned or looked after.
