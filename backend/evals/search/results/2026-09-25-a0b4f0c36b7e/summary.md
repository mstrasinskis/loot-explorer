# Search eval, 2026-09-25

- **Hash:** `a0b4f0c36b7e46f05da0406f274ca8a2fdf8d7948de3ab2fad2d37b47b76ab36`
- **Models:** `openai/gpt-5.6-luna` for the analysis, `voyageai/voyage-4-lite` for the embeddings
- **Searched:** 30 catalog queries, 22 knowledge-base questions, and 66 captured items
- **Cost:** $0.0069, with a cap of $0.05

## Catalog search

Recall@5 by query class:

| Configuration | Name | Listing | Descriptive | Similarity | All |
|---------------|---:|---:|---:|---:|---:|
| Full text | 50% | 56% | 19% | 0% | 33% |
| Vector | 100% | 88% | 100% | 92% | 95% |
| Both, fused | 100% | 88% | 100% | 92% | 95% |
| Hybrid | 100% | 100% | 81% | 92% | 93% |

MRR@10 by query class:

| Configuration | Name | Listing | Descriptive | Similarity | All |
|---------------|---:|---:|---:|---:|---:|
| Full text | 0.50 | 0.56 | 0.25 | 0.00 | 0.35 |
| Vector | 0.94 | 0.81 | 1.00 | 0.50 | 0.83 |
| Both, fused | 0.94 | 0.81 | 1.00 | 0.50 | 0.83 |
| Hybrid | 1.00 | 1.00 | 0.88 | 1.00 | 0.97 |

Listing queries over the whole list, and the latency of every query:

| Configuration | Listing precision | Listing recall | Latency median / max |
|---------------|------------------:|---------------:|---------------------:|
| Full text | 56% | 56% | 0.01 / 0.01 s |
| Vector | 25% | 88% | 0.26 / 0.33 s |
| Both, fused | 25% | 88% | 0.26 / 0.33 s |
| Hybrid | 82% | 100% | 1.25 / 1.97 s |

### Hybrid search failures

- `hdmi-cable`, "hdmi cable": Irrelevant: Braided USB-C cable, USB-C charging cable.
- `trousers`, "Show me my trousers": Irrelevant: Beige trench coat, Blue denim jacket, Black crew-neck T-shirt, Black slim-fit T-shirt, Light blue polo shirt, Navy wool blazer, Green cable-knit sweater.
- `jackets`, "Which jackets do I have?": Irrelevant: Black crew-neck T-shirt, Blue straight-leg jeans, Green cable-knit sweater, Olive cargo pants, Black slim-fit T-shirt, Light blue polo shirt.
- `rain-gear`, "something to keep me dry in the rain": Irrelevant: Two-person tent.
- `reading-in-bed`, "something to read in bed": missed Kindle Paperwhite.
- `tea`, "what can I make tea with?": Irrelevant: Fondue set, Nonstick frying pan.
- `camping`, "gear for a camping trip": Irrelevant: Yoga mat.
- `cycling`, "cycling gear": missed City bike, Bike helmet. Irrelevant: Yoga mat, Two-person tent, Insulated water bottle.
- `similar-cargo-pants`, "Find something similar to my cargo pants": Irrelevant: Beige trench coat, Blue denim jacket, Green rain boots.
- `similar-t-shirt`, "Do I have anything like my black crew-neck T-shirt?": Irrelevant: Light blue polo shirt, Blue denim jacket, Blue straight-leg jeans, Beige trench coat.
- `similar-usb-c-cable`, "Another cable like my white USB-C cable": Irrelevant: Universal travel adapter.
- `similar-chelsea-boots`, "Things similar to my Chelsea boots": Irrelevant: Black leather gloves, Beige trench coat, Brown leather wallet.
- `similar-trench-coat`, "Something similar to my trench coat": Irrelevant: Beige chinos, Blue straight-leg jeans.
- `similar-scarf`, "Anything like my paisley scarf?": missed Black leather gloves. Irrelevant: Navy wool blazer, Beige trench coat, Blue storage box, Light blue polo shirt.

## Knowledge base

| Chunk setting | Chunks | Configuration | Recall@5 | MRR@5 | Latency median / max |
|---------------|-------:|---------------|---------:|------:|---------------------:|
| `v1-500-50` | 291 | Full text | 45% | 0.43 | 0.00 / 0.00 s |
| `v1-500-50` | 291 | Vector | 100% | 1.00 | 0.24 / 0.42 s |
| `v1-500-50` | 291 | Hybrid | 100% | 1.00 | 0.24 / 0.42 s |
| `v1-1500-150` | 121 | Full text | 45% | 0.43 | 0.00 / 0.00 s |
| `v1-1500-150` | 121 | Vector | 100% | 1.00 | 0.24 / 0.42 s |
| `v1-1500-150` | 121 | Hybrid | 100% | 1.00 | 0.24 / 0.42 s |

Questions that the hybrid search misses:

- `v1-500-50`: none
- `v1-1500-150`: none

## Duplicate check

66 captured items are scored, 28 of them showing a seed item. 0 items match no golden label and 1 an uncertain pair, and they are left out.

| Threshold | Candidates | Found | Recall | Precision |
|----------:|-----------:|------:|-------:|----------:|
| 0.50 | 196 | 28 | 100% | 14% |
| 0.55 | 183 | 28 | 100% | 15% |
| 0.60 | 163 | 28 | 100% | 17% |
| 0.65 | 129 | 28 | 100% | 22% |
| 0.70 | 89 | 28 | 100% | 31% |
| 0.75 | 54 | 28 | 100% | 52% |
| 0.80 | 39 | 27 | 96% | 69% |
| 0.85 | 29 | 26 | 93% | 90% |
| 0.90 | 25 | 25 | 89% | 100% |
| 0.95 | 7 | 7 | 25% | 100% |

## Cost

| Calls | Requests | Tokens | Cost |
|-------|---------:|-------:|-----:|
| Seed item embeddings | 1 | 6725 | $0.0001 |
| Catalog query embeddings | 30 | 135 | $0.0000 |
| Query analysis | 30 | 22580 | $0.0056 |
| Question embeddings | 22 | 196 | $0.0000 |
| Library embeddings | 5 | 54643 | $0.0011 |
| Captured item embeddings | 1 | 6861 | $0.0001 |
| **Total** | 89 | 91140 | $0.0069 |
