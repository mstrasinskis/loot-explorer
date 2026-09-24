# Recognition eval, 2026-09-24

- **Prompt hash:** `c93aa50f8e8435ccb3a1c2deae3823dc630b1678b1ee4a1bb6c4156e70f1b5ce`
- **Photos:** `demo-clothing-01` (37 items), `demo-many-stuff-01` (30 items)
- **Runs:** 3 per photo and model, 36 of 36 calls made
- **Cost:** $0.4365, with a cap of $2.00

| Model | Box score | F1 | Recall | Precision | Category accuracy | Schema-valid | Failed runs | Dropped items | Latency median / max | Cost mean / total |
|-------|----------:|---:|-------:|----------:|------------------:|-------------:|-------------|--------------:|---------------------:|------------------:|
| `google/gemini-3.5-flash-lite` | 0.95 | 100% | 100% | 100% | 99% | 100% | none | 0 | 32.1 / 35.4 s | $0.0257 / $0.1541 |
| `openai/gpt-6-luna` | 0.00 | 0% | 0% | n/a | n/a | n/a | provider_timeout: 6 | 0 | 60.0 / 60.0 s | $0.0000 / $0.0000 |
| `openai/gpt-5.6-luna` | 0.26 | 49% | 36% | 80% | 99% | 100% | provider_timeout: 3 | 0 | 58.2 / 60.0 s | $0.0035 / $0.0208 |
| `deepseek/deepseek-v4.1-flash` | 0.00 | 0% | 0% | n/a | n/a | n/a | provider_timeout: 6 | 0 | 60.0 / 60.0 s | $0.0000 / $0.0000 |
| `google/gemini-3.8-flash` | 0.94 | 100% | 100% | 100% | 100% | 100% | none | 0 | 38.6 / 56.2 s | $0.0433 / $0.2595 |
| `google/gemma-4-31b-it` | 0.00 | 1% | 0% | 100% | 100% | 100% | provider_timeout: 5 | 0 | 60.0 / 60.0 s | $0.0003 / $0.0021 |
