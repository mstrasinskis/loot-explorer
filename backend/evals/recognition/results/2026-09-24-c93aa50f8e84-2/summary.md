# Recognition eval, 2026-09-24

- **Prompt hash:** `c93aa50f8e8435ccb3a1c2deae3823dc630b1678b1ee4a1bb6c4156e70f1b5ce`
- **Photos:** `demo-clothing-01` (37 items), `demo-many-stuff-01` (30 items)
- **Runs:** 3 per photo and model, 24 of 24 calls made
- **Timeout:** 120 s per call
- **Cost:** $0.1054, with a cap of $2.00

| Model | Box score | F1 | Recall | Precision | Category accuracy | Schema-valid | Failed runs | Dropped items | Latency median / max | Cost mean / total |
|-------|----------:|---:|-------:|----------:|------------------:|-------------:|-------------|--------------:|---------------------:|------------------:|
| `openai/gpt-6-luna` | 0.86 | 95% | 94% | 96% | 100% | 100% | none | 0 | 72.3 / 97.6 s | $0.0034 / $0.0205 |
| `openai/gpt-5.6-luna` | 0.56 | 76% | 76% | 76% | 99% | 100% | none | 0 | 46.4 / 56.8 s | $0.0076 / $0.0456 |
| `deepseek/deepseek-v4.1-flash` | 0.08 | 19% | 12% | 42% | 100% | 100% | provider_timeout: 4 | 0 | 120.0 / 120.0 s | $0.0055 / $0.0330 |
| `google/gemma-4-31b-it` | 0.13 | 25% | 14% | 100% | 100% | 50% | provider_timeout: 4, invalid_model_output: 1 | 0 | 120.0 / 120.0 s | $0.0011 / $0.0063 |
