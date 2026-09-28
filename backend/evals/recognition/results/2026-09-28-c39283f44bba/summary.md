# Recognition eval, 2026-09-28

- **Prompt hash:** `c39283f44bbaac6cbfe2234961f1dad56b782ed38d301c75b256df23d570dbf2`
- **Photos:** `demo-clothing-01` (37 items), `demo-many-stuff-01` (30 items)
- **Runs:** 3 per photo and model, 6 of 6 calls made
- **Timeout:** 60 s per call
- **Cost:** $0.1184, with a cap of $0.50

| Model | Box score | F1 | Recall | Precision | Category accuracy | Schema-valid | Failed runs | Dropped items | Latency median / max | Cost mean / total |
|-------|----------:|---:|-------:|----------:|------------------:|-------------:|-------------|--------------:|---------------------:|------------------:|
| `google/gemini-3.5-flash-lite` | 0.95 | 100% | 100% | 100% | 99% | 100% | none | 0 | 21.9 / 25.4 s | $0.0197 / $0.1184 |
