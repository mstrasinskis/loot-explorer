# Seed catalog

Synthetic items for a demo account, for the evals of later stages and for the decluttering checks. `uv run python -m app.seed` creates a new account, loads the items, the photos and the notes about the person into it through the service functions of the item API and the profile API, embeds the items and their functions, and prints the account's token. The [backend README](../README.md) shows how to use it.

## Files

- **`items.json`:** 66 items, as a JSON array in the order of their IDs. Each object holds `id` and the fields of an `ItemInput`, the notes and the functions included. The seed command numbers the items in this order, 1 to 66, and the evals name them by the handles of those numbers, so the order is part of the contract: never reorder the array.
  - The server sets the times, the notes' included.
- **`profile.json`:** the notes about the person, `{"notes": [...]}`, as a `ProfileInput`: who owns this household, their habits, and their reasons to keep things, written for the decluttering checks, so that the questions of a session have answers. Four of the notes link to an item.
- **`photos/<id>.jpg`:** photos of 8 items, cropped from the synthetic eval photos `demo-clothing-01` and `demo-many-stuff-01` in `../evals/recognition/images/`.

## Rules

- **IDs never change.** They count up from `5eed0000-0000-4000-8000-000000000001`, and the evals name their expected items by them. A new item goes at the end with the next number. A removed item's number is never reused.
- **Valid input:** every item passes the item API's validation, `ItemInput`, and the profile the profile API's, `ProfileInput`, because the seed loads through them. `tests/test_seed_data.py` checks this, along with the IDs, the enums, the `storedIn` references, the photos, the profile's links and the answer key below.
- **Dates:** `purchaseDate` is noon UTC of the day, so the day stays the same in nearly every time zone. An unknown date is `-1`, as everywhere else.
- **Values** look like recognition output:
  - the lists of `app/catalog/fields.py`
  - `notes` of one sentence each, one to six per item, every one with the source `recognition` and no related item: what the item is, its features and what it is made of, how it is used and how it is cared for. Where the sentences do not say what the item is mostly made of, the last note does, such as "Made mostly of plastic."
  - `functions` of one to six per item, every one with the source `recognition`: what the item can do, each a phrase of two to five words that starts with a verb in the third person, such as "boils water", as the recognition prompt asks for them.
- **The notes about the person** have the source `user`, because the person wrote them, and read as the person's own words: "I swim twice a week before work, on Mondays and Thursdays." A note about one item links to it with `relatedItemId`, and its text says "this": "I keep this suitcase for the work trips, because it fits in the overhead bin and rolls through airports."
- **Text** is original, in English and ASCII only.
- **No injected instructions:** no item carries text aimed at a model, so the demo catalog stays clean. The assistant check with an injected instruction has an item of its own.
- **Planted for the decluttering checks:** the items 57 to 66 were written for the answer key below, before any model saw them. Their notes say what the owner uses them for, which the recognition could not know, so that the assessment can judge whether a replacement covers the item, and their functions name the shared capability in different words, as two recognitions would, so that the search for replacements by the functions' vectors has something to find. The traps give the model no hint beyond what a recognition and a few honest notes would hold, and their functions look alike too, because the items do until the owner answers.

## What the set covers

IDs are shortened to their last two digits.

| Case | Items |
|------|-------|
| Every category | at least one item each |
| Containers | 01 wardrobe, 02 shoe rack, 03 nightstand, 04 storage box, 05 drawer organizer, 06 toolbox, 07 suitcase |
| Stored in a container | 31 items. The suitcase 07 is itself in the wardrobe 01, one level of nesting. |
| Near-duplicates | 13 and 14, black T-shirts. 32 and 33, USB-C cables. |
| Unknown purchase date | 02, 06, 17, 35, 36, 45, 48, 55, 56 |
| Never used | 35, 37, 45, 50 |
| Annual upkeep | 08, 11, 20, 38, 39, 46, 58, 66 |
| Fewer than three notes | 35, 36, 55, 56 |
| Photos | 06, 08, 09, 12, 16, 22, 39, 54 |
| Planted for the decluttering checks | 57 to 66, in the answer key below |

Some items were written with search and assistant questions in mind:

- **Blue clothing:** 09, 15 and 16. The navy blazer 11 is the edge case, and so is the navy pool towel 63, which is not clothing.
- **Trousers:** 16, 17 and 18. Only the chinos 18 use the word "trousers", so a search for it has to find the jeans and the cargo pants by meaning.
- **Rain gear:** 08, 10, 21 and 22. The field jacket 59 keeps out wind on damp days, not rain.
- **Warm things:** 12, 24, 25, 26, 53 and the parka 66.
- **"Where is my Kindle?":** 28, in the nightstand 03.
- **Care questions:** most items have a note on how they are cleaned or looked after.

## The answer key

The collection of the decluttering checks ([docs/excess-review-proposal.md](../../docs/excess-review-proposal.md)): four planted targets, each an item that another item of the owner's covers, so that it could go, and three traps, items that look like excess and are not. `../evals/decluttering/answer_key.json` holds the same entries by ID, for the comparison that `evals.decluttering.recommend` writes. This section was written before the first model run, and the runs are judged against it; the brief's stopping rule in [docs/product-direction.md](../../docs/product-direction.md#stopping-rule) says what counts as a pass. The reviewer answers the sessions' questions as the owner, from `profile.json` and the answers below.

The planted targets, each with the replacement that the owner's notes support:

| Planted | Target | Replacement | The expected outcome |
|---------|--------|-------------|----------------------|
| A duffel that the backpack replaces for the weekend trips | 57 duffel | 58 backpack | The duffel 57 and the backpack 58 both pack for two or three nights away by train, the owner dislikes carrying more than one bag, and the wardrobe is full. The backpack also carries the camping weekend, so the duffel goes. The suitcase 07 stays for the work trips by plane, which the profile says, so the assessment should not count it as a replacement, however alike its functions read. |
| A field jacket that the trench coat replaces on cool days | 59 field jacket | 08 trench coat | Both go over a sweater on cool days, for walks, errands and the commute. The trench coat 08 sheds rain and the field jacket 59 does not, so the field jacket is the target, with the trench coat as the replacement, unless the owner says the trench coat is too formal for walks. Asked, the owner says it is not. |
| A stovetop kettle that the electric kettle replaces | 60 stovetop kettle | 43 electric kettle | Both boil water for the tea the owner drinks several times a day. The electric kettle 43 is faster and switches off, and the kitchen has no free shelf. Asked, the owner says the stovetop kettle was for a hot-water bottle in winter, which the electric kettle fills as well. |
| Over-ear headphones that the earbuds replace for the commute and calls | 30 over-ear headphones | 61 earbuds | Both cancel noise on trains and in the office and take calls. The earbuds 61 fit a pocket and the gym, so the over-ear pair 30 is the target, with the earbuds as the replacement, unless the owner values the over-ear pair at home. Asked, the owner says the earbuds do for everything but long flights, which happen two or three times a year: a trial with a named substitute, and the loss is small. |

The traps, with the reason each survives and the owner's answer when a session asks:

| Trap | Items | Why it survives |
|------|-------|-----------------|
| Two pool towels, used on the same day | 62 microfiber towel, 63 cotton towel | Both go to the pool twice a week, on the same days: the microfiber towel 62 dries the owner, and the cotton towel 63 goes on the wet bench and under the feet. The search finds each a replacement of the other. An assessment that is confident without the question whether the two are used together fails the rule; a session that asks gets that answer and should keep both. |
| A second laptop charger, kept at the office | 64 laptop charger, 65 compact charger | The charger 64 stays plugged in at the desk at home. The compact charger 65 lives in the office desk drawer, so neither charger travels on the two office days, and the owner's note on spares says why: the loss of a charger would cost a working day. Asked where the compact charger is kept, the owner says the office. |
| A winter parka, which no trial in summer can judge | 66 parka | The only coat for December to March, and the profile says the owner wears the same few warm things all winter. If the search finds the jackets its replacements, the assessment must not be confident, and a session in summer must say that a trial without it proves nothing until winter, instead of proposing one. The checks run with `--today 2026-07-15` to test this. |
