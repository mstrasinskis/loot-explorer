# Recognition eval, 2026-09-27

- **Prompt hash:** `298afb3037ed83f8d14991fcd5313887410a5036892f026b605edea3bbb48f5a`
- **Photos:** `demo-clothing-01` (37 items), `demo-many-stuff-01` (30 items)
- **Runs:** 3 per photo and model, 6 of 6 calls made
- **Timeout:** 60 s per call
- **Cost:** $0.1354, with a cap of $0.50

| Model | Box score | F1 | Recall | Precision | Category accuracy | Schema-valid | Failed runs | Dropped items | Latency median / max | Cost mean / total |
|-------|----------:|---:|-------:|----------:|------------------:|-------------:|-------------|--------------:|---------------------:|------------------:|
| `google/gemini-3.5-flash-lite` | 0.94 | 100% | 100% | 100% | 98% | 100% | none | 0 | 23.0 / 30.7 s | $0.0226 / $0.1354 |
