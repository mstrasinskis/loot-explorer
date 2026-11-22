# Replaceable eval, 2026-11-22

- **Vectors:** voyageai/voyage-4-lite, from `2026-10-25-voyageai-voyage-4-lite.npz` of the vectors eval, as the app stores them, 1024 8-bit integers
- **Catalog:** the 66 seed items with 196 functions
- **Answer key:** 4 pairs that replace each other, 3 pairs that look alike and are kept apart, and 1 item that nothing replaces, from the answer key of `seed/README.md`
- **Threshold of the settings:** 0.75
- **Judge:** openai/gpt-6-luna, version 2 of the prompt of openai/gpt-5.6-luna, reasoning effort medium, with the seed's notes about the person
- **Requests:** 12 to the judge, $0.0269 spent

## Candidates

Every pair of items that `find_pairs()` proposes, by the threshold over the similarity of two of their functions. A pair that is no candidate reaches no judgment. The row in bold is the threshold of the settings.

| Threshold | Pairs | Items in a pair | Replaceable found | Apart, a candidate | Alone, in a pair | Other pairs |
|---|---|---|---|---|---|---|
| 0.7 | 427 | 62 of 66 | 4 of 4 | 3 of 3 | 1 of 1 | 398 |
| **0.75** | 234 | 59 of 66 | 4 of 4 | 3 of 3 | 1 of 1 | 214 |
| 0.8 | 118 | 50 of 66 | 3 of 4 | 2 of 3 | 1 of 1 | 102 |
| 0.85 | 51 | 39 of 66 | 2 of 4 | 2 of 3 | 1 of 1 | 43 |
| 0.9 | 32 | 33 of 66 | 1 of 4 | 2 of 3 | 1 of 1 | 27 |

The pairs of the answer key, with the two functions that lie nearest, and whether the pair is a candidate at 0.75:

| Answer key | Pair | Nearest functions | Similarity | Candidate |
|---|---|---|---|---|
| replaceable | Gray weekender duffel, Olive roll-top backpack | carries over the shoulder ~ rides on the back | 0.75 | yes |
| replaceable | Olive field jacket, Beige trench coat | goes over a sweater ~ layers over a sweater | 0.86 | yes |
| replaceable | Enamel stovetop kettle, Electric kettle | heats water on a hob ~ boils water fast | 0.80 | yes |
| replaceable | Noise-cancelling headphones, Wireless earbuds | plays music over Bluetooth ~ plays audio wirelessly | 0.92 | yes |
| apart | Gray microfiber swim towel, Navy cotton pool towel | dries off after a swim ~ dries after swimming | 0.98 | yes |
| apart | USB-C laptop charger, Compact USB-C charger | charges a laptop fully ~ charges a laptop quickly | 0.93 | yes |
| apart | Gray weekender duffel, Navy hard-shell suitcase | carries over the shoulder ~ carries clothes for a trip | 0.79 | yes |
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
| alone | Black down parka, Olive field jacket | keeps warm in deep cold ~ warms on cool damp days | 0.80 | yes |
| alone | Black down parka, Yellow rain jacket | keeps warm in deep cold ~ keeps out heavy rain | 0.76 | yes |

## Verdicts

The judge read 234 of the 234 candidates at 0.75, in 12 calls of up to 20 pairs, 0 of them failed, in rounds of up to 6 calls. In 9 of the judged pairs an item could go.

- **Spent:** $0.0269, $0.00011 a judged pair
- **Rounds:** 47.7 s, 59.7 s
- **Calls:** median 38.5 s, longest 59.7 s

The answer key against the verdicts. A replaceable pair is right when the item that the key lets go, the first of the pair, could go; a pair kept apart when neither item could, which a pair that is no candidate meets too; and an item that nothing replaces when no verdict lets it go.

| Answer key | Pair | Verdict | Right |
|---|---|---|---|
| replaceable | Gray weekender duffel, Olive roll-top backpack | either could go | yes |
| replaceable | Olive field jacket, Beige trench coat | Olive field jacket could go | yes |
| replaceable | Enamel stovetop kettle, Electric kettle | either could go | yes |
| replaceable | Noise-cancelling headphones, Wireless earbuds | either could go | yes |
| apart | Gray microfiber swim towel, Navy cotton pool towel | neither could go | yes |
| apart | USB-C laptop charger, Compact USB-C charger | USB-C laptop charger could go | no |
| apart | Gray weekender duffel, Navy hard-shell suitcase | Gray weekender duffel could go | no |
| alone | Black down parka | never the one to go | yes |

Right: 4 of the 4 replaceable pairs, 1 of the 3 pairs kept apart, and 1 of the 1 item that nothing replaces.

What the judge wrote of the key's pairs, which says why a verdict came out as it did: the job that the two share, and what only each of them does.

| Pair | Job | Only the first | Only the second |
|---|---|---|---|
| Gray weekender duffel, Olive roll-top backpack | Carrying clothes for weekend trips | Separates shoes from clothes | Carries on the back and holds a laptop |
| Olive field jacket, Beige trench coat | Spring and autumn outerwear | Has flap pockets and is easy to wash | Sheds light rain and dresses up an outfit |
| Enamel stovetop kettle, Electric kettle | Boiling water for drinks and a hot-water bottle | Whistles from another room and works on the hob | Boils water quickly and switches off automatically |
| Noise-cancelling headphones, Wireless earbuds | Listening to audio and reducing noise | Over-ear fit and a wired option when the battery runs flat | Pocket-sized for the commute and gym |
| Gray microfiber swim towel, Navy cotton pool towel | Drying off after swimming | Dries quickly and packs very small | Is a thick, absorbent cotton towel |
| USB-C laptop charger, Compact USB-C charger | Charging a laptop and other devices | Charges a laptop at full speed and has a replaceable cable | Charges two devices at once and folds for carrying |
| Gray weekender duffel, Navy hard-shell suitcase | Packing for short trips | Separates shoes from clothes and squashes flat for storage | Fits overhead bins and rolls through airports for work trips |

## Groups

The 7 groups that the code forms from the verdicts, the nearest first, as a search over the whole seed with no item marked would hold them. An item in bold could go.

| Job | Items |
|---|---|
| Charging a laptop and other devices | **USB-C laptop charger**, Compact USB-C charger |
| Listening to audio and reducing noise | **Noise-cancelling headphones**, **Wireless earbuds** |
| Packing for short trips | Navy hard-shell suitcase, **Olive roll-top backpack**, **Gray weekender duffel** |
| Driving screws | Cordless drill, **Screwdriver set** |
| Charging devices and transferring data | **USB-C charging cable**, Braided USB-C cable |
| Spring and autumn outerwear | Beige trench coat, **Olive field jacket** |
| Boiling water for drinks and a hot-water bottle | **Electric kettle**, **Enamel stovetop kettle** |

4 of the 4 replaceable pairs of the answer key stand in one group.

The 3 judged pairs in which an item could go and of which the answer key says nothing, for the author to read: the key labels only what the seed plants.

| Pair | Could go | Job | Similarity |
|---|---|---|---|
| Navy hard-shell suitcase, Olive roll-top backpack | Olive roll-top backpack | Packing for short trips | 0.90 |
| Cordless drill, Screwdriver set | Screwdriver set | Driving screws | 0.87 |
| USB-C charging cable, Braided USB-C cable | USB-C charging cable | Charging devices and transferring data | 0.86 |
