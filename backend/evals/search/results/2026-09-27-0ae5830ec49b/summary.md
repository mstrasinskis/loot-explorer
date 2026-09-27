# Search eval, 2026-09-27

- **Hash:** `0ae5830ec49bb2a059f38727b07b1b6d77793d15d51f430bc33bcd891aa02ac0`
- **Model:** `voyageai/voyage-4-lite` for the embeddings
- **Searched:** 30 catalog queries, 22 knowledge-base questions, and 66 captured items
- **Cost:** $0.0013, with a cap of $0.05

## Catalog search

Recall@5 by query class:

| Configuration | Name | Listing | Descriptive | Similarity | All |
|---------------|---:|---:|---:|---:|---:|
| Vector | 100% | 88% | 100% | 92% | 95% |

MRR@10 by query class:

| Configuration | Name | Listing | Descriptive | Similarity | All |
|---------------|---:|---:|---:|---:|---:|
| Vector | 0.94 | 0.81 | 1.00 | 0.50 | 0.83 |

Listing queries over the whole list, and the latency of every query:

| Configuration | Listing precision | Listing recall | Latency median / max |
|---------------|------------------:|---------------:|---------------------:|
| Vector | 25% | 88% | 0.24 / 0.56 s |

### Failures

- `kindle-question`, "Where is my Kindle?": Irrelevant: Hardcover novel, Brown leather wallet, Desk drawer organizer, Nightstand.
- `kindle-typo`, "kindel paperwhite": Irrelevant: Hardcover novel, MacBook Air 13-inch, Nightstand, First-aid kit.
- `macbook-typo`, "macbok": Irrelevant: Brown leather wallet, Braided USB-C cable, Black laptop backpack, USB-C charging cable.
- `drill-question`, "Where did I put the cordless drill?": Irrelevant: Toolbox, Desk drawer organizer, Screwdriver set, Universal travel adapter.
- `chelsea-boots`, "chelsea boots": Irrelevant: Green rain boots, White leather sneakers, Beige chinos, Black leather gloves.
- `trench-coat-typo`, "trench cot": Irrelevant: Two-person tent, Hallway shoe rack, Olive cargo pants, Tripod floor lamp.
- `fondue-set`, "fondue set": Irrelevant: Nonstick frying pan, Cooperative board game, Electric kettle, Spare house keys.
- `hdmi-cable`, "hdmi cable": Irrelevant: Braided USB-C cable, USB-C charging cable, Universal travel adapter, Mirrorless camera.
- `trousers`, "Show me my trousers": Irrelevant: Beige trench coat, Blue denim jacket, Black crew-neck T-shirt, Green rain boots, Black slim-fit T-shirt, Brown Chelsea boots, Navy wool blazer.
- `blue-clothing`, "All my blue clothing": Irrelevant: Black crew-neck T-shirt, Black slim-fit T-shirt, Olive cargo pants, Beige trench coat, Blue storage box, Beige chinos.
- `jackets`, "Which jackets do I have?": Irrelevant: Blue straight-leg jeans, Black leather gloves, Green cable-knit sweater, Paisley wool scarf, Olive cargo pants, Rust knit beanie.
- `toolbox-contents`, "What's in my toolbox?": Irrelevant: Toolbox, First-aid kit, Desk drawer organizer, Brown leather wallet, Spare house keys, Fondue set, Acoustic guitar, Blue storage box.
- `storage-box-contents`, "What is in the blue storage box?": missed Rust knit beanie, Black leather gloves, Paisley wool scarf, LED string lights. Irrelevant: Blue storage box, Desk drawer organizer, Spare house keys, Toolbox, Navy hard-shell suitcase, Bedroom wardrobe, Insulated water bottle, Blue denim jacket, Blue straight-leg jeans, Brown leather wallet.
- `shoes`, "Show me all my shoes": Irrelevant: Hallway shoe rack, Blue straight-leg jeans, Black leather gloves, Beige chinos, Olive cargo pants, Brown leather wallet, Bedroom wardrobe.
- `cables`, "What cables do I have?": Irrelevant: Screwdriver set, Green cable-knit sweater, LED string lights, Black leather gloves, Desk drawer organizer, Olive cargo pants.
- `black-electronics`, "My black electronics": Irrelevant: HDMI cable, Black leather gloves, MacBook Air 13-inch, Black laptop backpack, USB-C charging cable, Braided USB-C cable, Toolbox.
- `rain-gear`, "something to keep me dry in the rain": Irrelevant: Two-person tent.
- `reading-in-bed`, "something to read in bed": Irrelevant: Nightstand, Wool throw blanket, Blue storage box.
- `tea`, "what can I make tea with?": Irrelevant: Fondue set, Paisley wool scarf, Wool throw blanket, Insulated water bottle.
- `camping`, "gear for a camping trip": Irrelevant: Olive cargo pants, Black laptop backpack, Navy umbrella, Bike helmet.
- `cycling`, "cycling gear": Irrelevant: Blue denim jacket, Blue straight-leg jeans, Olive cargo pants.
- `cat`, "things for my cat": Irrelevant: Rust knit beanie, Paisley wool scarf, Wool throw blanket, Blue storage box.
- `repairs`, "tools for fixing things around the house": Irrelevant: Upright vacuum cleaner, Spare house keys.
- `similar-cargo-pants`, "Find something similar to my cargo pants": Irrelevant: Olive cargo pants, Blue denim jacket, Beige trench coat.
- `similar-t-shirt`, "Do I have anything like my black crew-neck T-shirt?": Irrelevant: Black crew-neck T-shirt, Light blue polo shirt, Green cable-knit sweater, Blue denim jacket.
- `similar-usb-c-cable`, "Another cable like my white USB-C cable": Irrelevant: USB-C charging cable, Universal travel adapter, LED string lights, Desk drawer organizer.
- `similar-chelsea-boots`, "Things similar to my Chelsea boots": Irrelevant: Brown Chelsea boots, Beige chinos, Blue straight-leg jeans.
- `similar-trench-coat`, "Something similar to my trench coat": Irrelevant: Beige trench coat, Olive cargo pants.
- `similar-scarf`, "Anything like my paisley scarf?": missed Black leather gloves. Irrelevant: Paisley wool scarf, Light blue polo shirt, Olive cargo pants, Navy wool blazer.

## Knowledge base

| Chunk setting | Chunks | Configuration | Recall@5 | MRR@5 | Latency median / max |
|---------------|-------:|---------------|---------:|------:|---------------------:|
| `v1-500-50` | 291 | Full text | 45% | 0.43 | 0.00 / 0.00 s |
| `v1-500-50` | 291 | Vector | 100% | 1.00 | 0.23 / 0.57 s |
| `v1-500-50` | 291 | Hybrid | 100% | 1.00 | 0.23 / 0.57 s |
| `v1-1500-150` | 121 | Full text | 45% | 0.43 | 0.00 / 0.00 s |
| `v1-1500-150` | 121 | Vector | 100% | 1.00 | 0.23 / 0.57 s |
| `v1-1500-150` | 121 | Hybrid | 100% | 1.00 | 0.23 / 0.57 s |

Questions that the hybrid search misses:

- `v1-500-50`: none
- `v1-1500-150`: none

## Duplicate check

66 captured items are scored, 28 of them showing a seed item. 0 items match no golden label and 1 an uncertain pair, and they are left out.

| Threshold | Candidates | Found | Recall | Precision |
|----------:|-----------:|------:|-------:|----------:|
| 0.50 | 198 | 28 | 100% | 14% |
| 0.55 | 192 | 28 | 100% | 15% |
| 0.60 | 177 | 28 | 100% | 16% |
| 0.65 | 142 | 28 | 100% | 20% |
| 0.70 | 100 | 28 | 100% | 28% |
| 0.75 | 63 | 28 | 100% | 44% |
| 0.80 | 39 | 27 | 96% | 69% |
| 0.85 | 27 | 26 | 93% | 96% |
| 0.90 | 21 | 21 | 75% | 100% |
| 0.95 | 1 | 1 | 4% | 100% |

## Cost

| Calls | Requests | Tokens | Cost |
|-------|---------:|-------:|-----:|
| Seed item embeddings | 1 | 5654 | $0.0001 |
| Catalog query embeddings | 30 | 135 | $0.0000 |
| Question embeddings | 22 | 196 | $0.0000 |
| Library embeddings | 5 | 54643 | $0.0011 |
| Captured item embeddings | 1 | 2976 | $0.0001 |
| **Total** | 59 | 63604 | $0.0013 |
