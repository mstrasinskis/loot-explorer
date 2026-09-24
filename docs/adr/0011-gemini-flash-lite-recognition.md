# ADR-0011: Gemini 3.5 Flash Lite stays the recognition model

**Status:** Accepted · 2026-09-24

This ADR records the choice that [ADR-0003](0003-single-recognition-model.md) left to the [Stage 2](../plans/stage-2-recognition-eval.md) eval.

## Context

ADR-0003 allows one recognition model in production, set by `RECOGNITION_MODEL`. Until an eval chose one, the default stayed `google/gemini-3.5-flash-lite`, the frontend's old default.

Before the run, the author set the [decision rule](../plans/stage-2-recognition-eval.md#decision-rule-and-candidates):

- The model with the highest box score wins. The boxes decide, because they are the slowest thing for the user to fix by hand.
- There are no thresholds. A timeout or a broken answer counts as a run that found nothing. Calls time out after 60 s, as in the app.
- Cost breaks a tie, then latency.
- The other metrics, the description score included, are reported but do not decide.

On 2026-09-24, the author ran the baseline and five candidates on the two synthetic photos, which hold 67 items, with three runs per photo. Then the description judge scored the descriptions. By their own count, the eval cost $0.44 and the judge $0.01. The real spend was higher, because the eval's count leaves out its 20 timed-out calls, which OpenRouter bills too. The [results](../../backend/evals/recognition/results/2026-09-24-c93aa50f8e84/summary.md):

| Model | Box score | F1 | Failed runs | Latency median / max | Cost per run | Description score |
|-------|----------:|---:|-------------|---------------------:|-------------:|------------------:|
| `google/gemini-3.5-flash-lite` | 0.953 | 100% | none | 32.1 / 35.4 s | $0.026 | 0.57 |
| `google/gemini-3.8-flash` | 0.944 | 100% | none | 38.6 / 56.2 s | $0.043 | 0.65 |
| `openai/gpt-5.6-luna` | 0.256 | 49% | 3 of 6, timeouts | 58.2 / 60.0 s | $0.0035 | 0.60 |
| `google/gemma-4-31b-it` | 0.004 | 1% | 5 of 6, timeouts | 60.0 / 60.0 s | $0.0003 | 0.53 |
| `openai/gpt-6-luna` | 0.000 | 0% | 6 of 6, timeouts | 60.0 / 60.0 s | $0 | n/a |
| `deepseek/deepseek-v4.1-flash` | 0.000 | 0% | 6 of 6, timeouts | 60.0 / 60.0 s | $0 | n/a |

A run sends one photo to one model. A timed-out run reports no usage, so it counts as free, although OpenRouter bills it in full. So the four models that timed out cost more than the table shows.

- **The two Gemini Flash models are close.** Both find every item in every run, with no extra ones. The baseline's boxes are closer to the golden boxes on 50 of the 67 items, averaged over the three runs. Even if the difference counted as a tie, the tie-breakers would pick the baseline: it costs about 40% less and answers sooner. Gemini 3.8 Flash's slowest run took 56 s, near the timeout.
- **The golden boxes come from no model.** An agent drew them by eye on the photos, so they favor no model's answers.
- **The other four models lost to the timeout,** so the eval says little about their boxes.
  - `openai/gpt-6-luna` and `deepseek/deepseek-v4.1-flash` answered no call in time.
  - `google/gemma-4-31b-it` answered once, in 1.7 s, with one item.
  - `openai/gpt-5.6-luna` answered only on the photo of 30 items. Its boxes there scored 0.57, against the baseline's 0.96.
  - The request sets no reasoning effort, so the OpenAI models reason at medium effort and DeepSeek at high.
- **By the judge, Gemini 3.8 Flash describes better:** 0.65 against 0.57, and higher on 58 of the 67 items. No one has checked the judge's scores against a person's ([debt.md](../debt.md#provisional-description-judge)), and the descriptions do not decide.

## Decision

- `google/gemini-3.5-flash-lite` stays the recognition model and the default of `RECOGNITION_MODEL`.
- The choice is provisional, because it rests on two synthetic photos and the top two models are close. [debt.md](../debt.md#provisional-recognition-model) tracks it.

## Consequences

- Nothing changes in the code or the configuration, so the request body and Stage 1's golden fixtures stay as they are.
- Recognizing a photo of 30 to 37 items takes 24–35 s and costs $0.02–0.03.
- The descriptions are weaker than Gemini 3.8 Flash's, by the judge's unchecked scores. The user fixes a poor one by hand. [Recognizing one item again](../backlog.md#recognize-one-item-again), in the backlog, could help later.
- A later eval, for example after a prompt change or with more photos, may pick another model. A new ADR then supersedes this one, and the default switches in its own commit.
