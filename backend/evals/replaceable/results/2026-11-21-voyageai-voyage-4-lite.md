# Replaceable eval, 2026-11-21

- **Vectors:** voyageai/voyage-4-lite, from `2026-10-25-voyageai-voyage-4-lite.npz` of the vectors eval, as the app stores them, 1024 8-bit integers
- **Catalog:** the 66 seed items with 196 functions
- **Answer key:** 4 pairs that replace each other, 3 pairs that look alike and are kept apart, and 1 item that nothing replaces, from the answer key of `seed/README.md`
- **Threshold of the settings:** 0.8
- **Requests:** none. No model judged a pair.

## Candidates

Every pair of items that `find_replacements()` finds for either of the two, by the threshold over the similarity of two of their functions. A pair that is no candidate reaches no judgment. The row in bold is the threshold of the settings.

| Threshold | Pairs | Items in a pair | Replaceable found | Apart, a candidate | Alone, in a pair | Other pairs |
|---|---|---|---|---|---|---|
| 0.7 | 256 | 62 of 66 | 4 of 4 | 3 of 3 | 1 of 1 | 237 |
| 0.75 | 191 | 59 of 66 | 4 of 4 | 3 of 3 | 1 of 1 | 173 |
| **0.8** | 112 | 50 of 66 | 3 of 4 | 2 of 3 | 1 of 1 | 96 |
| 0.85 | 51 | 39 of 66 | 2 of 4 | 2 of 3 | 1 of 1 | 43 |
| 0.9 | 32 | 33 of 66 | 1 of 4 | 2 of 3 | 1 of 1 | 27 |

The pairs of the answer key, with the two functions that lie nearest, and whether the pair is a candidate at 0.8:

| Answer key | Pair | Nearest functions | Similarity | Candidate |
|---|---|---|---|---|
| replaceable | Gray weekender duffel, Olive roll-top backpack | carries over the shoulder ~ rides on the back | 0.75 | no |
| replaceable | Olive field jacket, Beige trench coat | goes over a sweater ~ layers over a sweater | 0.86 | yes |
| replaceable | Enamel stovetop kettle, Electric kettle | heats water on a hob ~ boils water fast | 0.80 | yes |
| replaceable | Noise-cancelling headphones, Wireless earbuds | plays music over Bluetooth ~ plays audio wirelessly | 0.92 | yes |
| apart | Gray microfiber swim towel, Navy cotton pool towel | dries off after a swim ~ dries after swimming | 0.98 | yes |
| apart | USB-C laptop charger, Compact USB-C charger | charges a laptop fully ~ charges a laptop quickly | 0.93 | yes |
| apart | Gray weekender duffel, Navy hard-shell suitcase | carries over the shoulder ~ carries clothes for a trip | 0.79 | no |
| alone | Black down parka, Black leather gloves | warms the hands in pockets ~ warms the hands | 0.94 | yes |
| alone | Black down parka, Green cable-knit sweater | keeps warm in deep cold ~ traps heat on cold days | 0.91 | yes |
| alone | Black down parka, Light blue polo shirt | keeps warm in deep cold ~ keeps cool on warm days | 0.86 | yes |
| alone | Black down parka, Rust knit beanie | warms the hands in pockets ~ warms the head and ears | 0.85 | yes |
| alone | Black down parka, Wool throw blanket | keeps warm in deep cold ~ warms on chilly evenings | 0.85 | yes |
| alone | Black down parka, Beige trench coat | blocks wind and snow ~ blocks wind on cool days | 0.85 | yes |
| alone | Black down parka, Green rain boots | warms the hands in pockets ~ warms feet with thick socks | 0.84 | yes |
| alone | Black down parka, Paisley wool scarf | warms the hands in pockets ~ warms the neck | 0.83 | yes |
| alone | Black down parka, Bike helmet | covers the head ~ vents the head | 0.83 | yes |
| alone | Black down parka, Insulated water bottle | keeps warm in deep cold ~ keeps drinks hot | 0.82 | yes |
| alone | Black down parka, Brown Chelsea boots | keeps warm in deep cold ~ serves in the cold months | 0.82 | yes |

## Shortlist

What a decluttering run over the whole catalog sends to the assessment at 0.8: of the 50 items with a replacement, 10 with every function covered, the first 5 by `shortlist()`, of which no two could replace each other. The assessment sees no other item, and the session opens on one of these.

| Place | Item | Functions covered | Replacements |
|---|---|---|---|
| 1 | Navy wool blazer | 100% | Olive field jacket, Blue denim jacket, Olive cargo pants, Beige trench coat, Wireless earbuds, Brown leather wallet |
| 2 | Screwdriver set | 100% | Cordless drill |
| 3 | Black slim-fit T-shirt | 100% | Beige trench coat, Yellow rain jacket, Black crew-neck T-shirt, Olive field jacket, Rust knit beanie |
| 4 | Light blue polo shirt | 100% | Green cable-knit sweater, Black down parka, Blue denim jacket, Beige trench coat, Olive field jacket, Insulated water bottle |
| 10 | USB-C laptop charger | 100% | Braided USB-C cable, Universal travel adapter, USB-C charging cable, Compact USB-C charger, MacBook Air 13-inch, Noise-cancelling headphones |

The pairs of these items with their replacements, against the answer key: replaceable pairs 0 of 4, pairs kept apart 1 of 3, items that nothing replaces 1 of 1, and 22 other pairs.

The items that the answer key lets go:

| Item | Place among the 50 | On the shortlist | Replacement found |
|---|---|---|---|
| Gray weekender duffel | 48 | no | no |
| Olive field jacket | 8 | no | yes |
| Enamel stovetop kettle | 19 | no | yes |
| Noise-cancelling headphones | 39 | no | yes |
