# ADR-0011: Gemini 3.5 Flash Lite stays the recognition model

**Status:** Accepted · 2026-09-24 · Updated 2026-10-04

This ADR records the choice that [ADR-0003](0003-single-recognition-model.md) left to the [Stage 2](../roadmap.md#stages) eval.

## Context

ADR-0003 allows one recognition model in production, set by `RECOGNITION_MODEL`. Until an eval chose one, the default stayed `google/gemini-3.5-flash-lite`, the frontend's old default.

Before the run, the author set the decision rule:

- The model with the highest box score wins. The boxes decide, because they are the slowest thing for the user to fix by hand.
- There are no thresholds. A timeout or a broken answer counts as a run that found nothing. Calls time out after 60 s, as in the app.
- Cost breaks a tie, then latency.
- The other metrics, the description score included, are reported but do not decide.

On 2026-09-24, the author ran the baseline and five candidates on the two synthetic photos, which hold 67 items, with three runs per photo. Four candidates timed out on half of their runs or more, so the author ran those four again with a timeout of 120 s. The Gemini models were not run again, because their slowest run took 56 s. Then a description judge, a text model that compared each description with a golden one, scored the descriptions of both runs. The summaries of both runs have every metric. They are in git, because the eval has since dropped the golden boxes: `git show 934dbe9:backend/evals/recognition/results/`. The box score is the mean over the golden items of the IoU of the item's matched box, or 0 for a missed one, and F1 comes from a greedy one-to-one match at IoU ≥ 0.5. The table below takes the Gemini models from the first run and the other four from the re-run:

| Model | Timeout | Box score | F1 | Failed runs | Latency median / max | Cost per run | Description score |
|-------|--------:|----------:|---:|-------------|---------------------:|-------------:|------------------:|
| `google/gemini-3.5-flash-lite` | 60 s | 0.953 | 100% | none | 32.1 / 35.4 s | $0.026 | 0.57 |
| `google/gemini-3.8-flash` | 60 s | 0.944 | 100% | none | 38.6 / 56.2 s | $0.043 | 0.65 |
| `openai/gpt-6-luna` | 120 s | 0.856 | 95% | none | 72.3 / 97.6 s | $0.0034 | 0.57 |
| `openai/gpt-5.6-luna` | 120 s | 0.562 | 76% | none | 46.4 / 56.8 s | $0.0076 | 0.57 |
| `google/gemma-4-31b-it` | 120 s | 0.126 | 25% | 5 of 6: 4 timeouts, 1 broken answer | 120.0 / 120.0 s | $0.0011 | 0.57 |
| `deepseek/deepseek-v4.1-flash` | 120 s | 0.082 | 19% | 4 of 6, timeouts | 120.0 / 120.0 s | $0.0055 | 0.58 |

A run sends one photo to one model. A timed-out run reports no usage, so it counts as free, although OpenRouter bills it in full. So Gemma and DeepSeek cost more than the table shows. By their own count, the first run cost $0.44, the re-run $0.11, and the judge $0.01 on each. The real spend was higher, because the counts leave out the 28 calls that timed out.

- **The two Gemini Flash models are close.** Both find every item in every run, with no extra ones. The baseline's boxes are closer to the golden boxes on 50 of the 67 items, averaged over the three runs. Even if the difference counted as a tie, the tie-breakers would pick the baseline: it costs about 40% less and answers sooner. Gemini 3.8 Flash's slowest run took 56 s, near the timeout.
- **The golden boxes come from no model.** An agent drew them by eye on the photos, so they favor no model's answers.
- **With 120 s, the OpenAI models answered every run, and their boxes are worse.** So the baseline wins with either timeout.
  - `openai/gpt-6-luna` comes third. It finds 94% of the items, but misses the keyboard and the flashlight in every run, and the baseline's boxes are closer on 57 of the 67 items. It costs about 87% less than the baseline. But 5 of its 6 runs took over 60 s, so the app would need a timeout of at least 100 s.
  - `openai/gpt-5.6-luna` answered every run within 57 s this time, though half its runs timed out at 60 s in the first run. Nearly a quarter of its boxes match no golden box, and those that match are looser: their mean IoU is 0.74, against the baseline's 0.95.
- **Gemma and DeepSeek timed out on most runs even with 120 s,** so the eval says little about their boxes. Their only valid answers came on the photo of 30 items: Gemma's one found 29 of them, and DeepSeek's two found 8 and 17.
- **The request sets no reasoning effort,** so the OpenAI models reason at medium effort and DeepSeek at high.
- **By the judge, Gemini 3.8 Flash describes better:** 0.65 against the baseline's 0.57, and higher on 58 of the 67 items. The other four score 0.57 or 0.58, like the baseline. No one has checked the judge's scores against a person's, and the descriptions do not decide.

## Decision

- `google/gemini-3.5-flash-lite` stays the recognition model and the default of `RECOGNITION_MODEL`.
- The choice is provisional, because it rests on two synthetic photos and the top two models are close. [backlog.md](../backlog.md#provisional-recognition-model) tracks it.

## Consequences

- Nothing changes in the code or the configuration, so the request body and Stage 1's golden fixtures stay as they are.
- Recognizing a photo of 30 to 37 items takes 24–35 s and costs $0.02–0.03.
- The descriptions are weaker than Gemini 3.8 Flash's, by the judge's unchecked scores. The user fixes a poor one by hand. [Recognizing one item again](../backlog.md#recognize-one-item-again), in the backlog, could help later.
- A later run of the eval, which now puts a candidate beside the configured model for a check by eye ([architecture.md](../architecture.md#recognition-eval)), may pick another model. A new ADR then supersedes this one, and the default switches in its own commit.
