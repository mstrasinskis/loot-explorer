# Vectors eval, 2026-11-22

- **Model:** voyageai/voyage-4-lite, 1024 dimensions
- **Embedded:** 66 seed items with 196 functions, 30 queries and 67 recognitions, $0.00027, measured again from `2026-10-25-voyageai-voyage-4-lite.npz`
- **Thresholds:** the duplicate check 0.85, the functions 0.75
- **Formats:** a vector's first dimensions, as 32-bit floats, 16-bit floats or 8-bit integers scaled to the vector's largest value. The stored side alone takes the format: a query or a recognition is only cut to its dimensions.

## Size and drift

The size of 1000 items with 3.0 functions each, as the seed has, without the header and the seal. The catalog search, the duplicate check and Before you buy read the items' embeddings; the search for replaceable things reads the functions too. The drift is how far the cosine similarities moved from the full vectors', mean and largest.

| Format | Vector | Embeddings | With functions | Item drift | Function drift |
|---|---|---|---|---|---|
| 1024 float32 | 4096 B | 4.10 MB | 16.26 MB | 0.0000 / 0.0000 | 0.0000 / 0.0000 |
| 1024 float16 | 2048 B | 2.05 MB | 8.13 MB | 0.0000 / 0.0000 | 0.0000 / 0.0000 |
| 1024 int8 | 1024 B | 1.02 MB | 4.06 MB | 0.0002 / 0.0009 | 0.0002 / 0.0012 |
| 512 float32 | 2048 B | 2.05 MB | 8.13 MB | 0.0205 / 0.0995 | 0.0167 / 0.0896 |
| 512 float16 | 1024 B | 1.02 MB | 4.06 MB | 0.0205 / 0.0995 | 0.0167 / 0.0896 |
| 512 int8 | 512 B | 0.51 MB | 2.03 MB | 0.0205 / 0.0996 | 0.0167 / 0.0901 |
| 256 float32 | 1024 B | 1.02 MB | 4.06 MB | 0.0350 / 0.2080 | 0.0302 / 0.1539 |
| 256 float16 | 512 B | 0.51 MB | 2.03 MB | 0.0350 / 0.2080 | 0.0302 / 0.1539 |
| 256 int8 | 256 B | 0.26 MB | 1.02 MB | 0.0350 / 0.2078 | 0.0302 / 0.1533 |

## Catalog search

30 queries. The first result, the overlap of the top 10 and the same top 10 in order compare with the full vectors; recall@5 and MRR with the expected items.

| Format | Same first | Top-10 overlap | Same top 10 | Recall@5 | MRR |
|---|---|---|---|---|---|
| 1024 float32 | 30 of 30 | 100% | 30 of 30 | 93% | 0.819 |
| 1024 float16 | 30 of 30 | 100% | 30 of 30 | 93% | 0.819 |
| 1024 int8 | 30 of 30 | 99% | 26 of 30 | 93% | 0.819 |
| 512 float32 | 29 of 30 | 87% | 0 of 30 | 92% | 0.799 |
| 512 float16 | 29 of 30 | 87% | 0 of 30 | 92% | 0.799 |
| 512 int8 | 29 of 30 | 87% | 0 of 30 | 92% | 0.799 |
| 256 float32 | 26 of 30 | 80% | 0 of 30 | 89% | 0.794 |
| 256 float16 | 26 of 30 | 80% | 0 of 30 | 89% | 0.794 |
| 256 int8 | 26 of 30 | 80% | 0 of 30 | 89% | 0.794 |

## Duplicate check

67 recognitions, 28 of them of a seed item. Recall and precision at 0.85 against the labels; the candidates against the full vectors'. The equivalent threshold is the nearest to the given one whose decisions over every recognition and item differ least from the full vectors', with the pairs that still differ.

| Format | Recall | Precision | Same candidates | Equivalent threshold | Pairs off |
|---|---|---|---|---|---|
| 1024 float32 | 93% | 87% | 67 of 67 | 0.850 | 0 |
| 1024 float16 | 93% | 87% | 67 of 67 | 0.850 | 0 |
| 1024 int8 | 93% | 87% | 67 of 67 | 0.850 | 0 |
| 512 float32 | 93% | 90% | 66 of 67 | 0.850 | 1 |
| 512 float16 | 93% | 90% | 66 of 67 | 0.850 | 1 |
| 512 int8 | 93% | 90% | 66 of 67 | 0.850 | 1 |
| 256 float32 | 93% | 84% | 64 of 67 | 0.864 | 1 |
| 256 float16 | 93% | 84% | 64 of 67 | 0.864 | 1 |
| 256 int8 | 93% | 84% | 64 of 67 | 0.864 | 1 |

## Replaceable pairs

The partners of each of the 66 seed items in the pairs that the search for replaceable things proposes at 0.75, against the full vectors', the matches of functions that found the pairs, and the 8 pairs planted in the answer key. The equivalent threshold is over every pair of two items' functions.

| Format | Same partners | Matches gained / lost | Planted found | Equivalent threshold | Pairs off |
|---|---|---|---|---|---|
| 1024 float32 | 66 of 66 | 0 / 0 | 8 of 8 | 0.750 | 0 |
| 1024 float16 | 66 of 66 | 0 / 0 | 8 of 8 | 0.750 | 0 |
| 1024 int8 | 63 of 66 | 2 / 0 | 8 of 8 | 0.750 | 0 |
| 512 float32 | 35 of 66 | 14 / 28 | 8 of 8 | 0.751 | 39 |
| 512 float16 | 35 of 66 | 14 / 28 | 8 of 8 | 0.751 | 39 |
| 512 int8 | 35 of 66 | 14 / 28 | 8 of 8 | 0.751 | 39 |
| 256 float32 | 22 of 66 | 24 / 50 | 8 of 8 | 0.750 | 72 |
| 256 float16 | 22 of 66 | 24 / 50 | 8 of 8 | 0.750 | 72 |
| 256 int8 | 21 of 66 | 25 / 50 | 8 of 8 | 0.750 | 72 |

## Differences from the full vectors

- **1024 float16:** none
- **1024 int8:** none
- **512 float32:**
  - query `reading-in-bed`: first Nightstand, was Hardcover novel
  - recognition Purple t-shirt: nothing, was Black slim-fit T-shirt
- **512 float16:**
  - query `reading-in-bed`: first Nightstand, was Hardcover novel
  - recognition Purple t-shirt: nothing, was Black slim-fit T-shirt
- **512 int8:**
  - query `reading-in-bed`: first Nightstand, was Hardcover novel
  - recognition Purple t-shirt: nothing, was Black slim-fit T-shirt
- **256 float32:**
  - query `trench-coat-typo`: first Beige trench coat, was Two-person tent
  - query `shoes`: first Hallway shoe rack, was White leather sneakers
  - query `warm-things`: first Wool throw blanket, was Rust knit beanie
  - query `reading-in-bed`: first Nightstand, was Hardcover novel
  - recognition Purple t-shirt: nothing, was Black slim-fit T-shirt
  - recognition Jeans: Blue straight-leg jeans, Blue denim jacket, was Blue straight-leg jeans
  - recognition Backpack: Black laptop backpack, Olive roll-top backpack, was Black laptop backpack
- **256 float16:**
  - query `trench-coat-typo`: first Beige trench coat, was Two-person tent
  - query `shoes`: first Hallway shoe rack, was White leather sneakers
  - query `warm-things`: first Wool throw blanket, was Rust knit beanie
  - query `reading-in-bed`: first Nightstand, was Hardcover novel
  - recognition Purple t-shirt: nothing, was Black slim-fit T-shirt
  - recognition Jeans: Blue straight-leg jeans, Blue denim jacket, was Blue straight-leg jeans
  - recognition Backpack: Black laptop backpack, Olive roll-top backpack, was Black laptop backpack
- **256 int8:**
  - query `trench-coat-typo`: first Beige trench coat, was Two-person tent
  - query `shoes`: first Hallway shoe rack, was White leather sneakers
  - query `warm-things`: first Wool throw blanket, was Rust knit beanie
  - query `reading-in-bed`: first Nightstand, was Hardcover novel
  - recognition Purple t-shirt: nothing, was Black slim-fit T-shirt
  - recognition Jeans: Blue straight-leg jeans, Blue denim jacket, was Blue straight-leg jeans
  - recognition Backpack: Black laptop backpack, Olive roll-top backpack, was Black laptop backpack
