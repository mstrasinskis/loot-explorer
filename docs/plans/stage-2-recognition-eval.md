# Stage 2 — Recognition evaluation and model choice

**Status:** Done · **Depends on:** Stage 1 · **Decisions:** [ADR-0003](../adr/0003-single-recognition-model.md), [ADR-0011](../adr/0011-gemini-flash-lite-recognition.md)

## Goal

Choose the single production recognition model with measured quality, cost and latency. Make prompt changes measurable instead of anecdotal.

The eval stays as simple as possible, as the author decided on 2026-09-24.

**Out of scope:** changing the API contract, adding a per-user model choice, and growing the photo set.

## Dataset

- **Two synthetic photos,** `demo-clothing-01.jpg` and `demo-many-stuff-01.jpg`, as the author decided on 2026-09-24.
  - They moved from `frontend/tests/assets/` to `backend/evals/recognition/images/` as PNGs.
  - They are stored as the app uploads them: the longer side at 1024 px, JPEG at quality 80. They were converted once with macOS `sips`, so the harness needs no image library.
  - The set has no safety negatives, so the eval does not check the safety rules.
- Ground truth goes in `backend/evals/recognition/cases/<image name without extension>.json`:

  ```json
  {
    "items": [
      {
        "label": "White sneakers", "box_2d": [802, 17, 935, 99], "category": "footwear",
        "description": "A pair of white low-top leather sneakers with white laces and flat white soles."
      },
      {
        "label": "Black leggings", "box_2d": [504, 471, 789, 550], "category": ["clothing", "sports"],
        "description": "Plain black full-length leggings with a wide waistband."
      }
    ]
  }
  ```

  - `box_2d` is `[ymin, xmin, ymax, xmax]` on the 0–1000 scale, like the model output.
  - `label` is for people and is never scored. It is unique within a photo, because the results name each matched item by its label.
  - `category` is one value, or a list of values that all count as correct, for items the prompt's category hints leave open.
  - `description` is the golden description, which the [description judge](#description-judge) compares the model's descriptions against:
    - one or two sentences on what the photo shows: color, material, pattern, shape and parts
    - no uses and no guesses, such as a brand or a material that the photo does not show
    - thorough, because the judge counts a detail that the golden lacks as unsupported
  - A pair, such as shoes or gloves, is one item, as the prompt asks.
- An agent drafts the ground truth, descriptions included, from the photos. The author reviews it before the first run.

## Stage 1 smoke test

On 2026-09-24, the Stage 1 smoke test sent each synthetic photo once through the app, with the Stage 1 prompt and `google/gemini-3.5-flash-lite`. The app resized each photo to about 120 KB before the upload.

| Photo | Result | Prompt / completion tokens | Cost (USD) | Backend latency |
|-------|--------|----------------------------|-----------:|----------------:|
| `demo-stuff-01.jpg` | 11 items | 3,297 / 3,161 | 0.0089 | 9.6 s |
| `demo-duplicated-stuff-01.jpg` | 9 items | 3,297 / 2,609 | 0.0075 | 8.2 s |
| `demo-many-stuff-01.png` | `invalid_model_output` | 3,315 / 9,024 | 0.0236 | 24.0 s |
| `demo-clothing-01.png` | `invalid_model_output` | 3,315 / 10,763 | 0.0279 | 30.0 s |

- **Both eval photos failed validation.** Their outputs were 33,775 and 37,889 characters long, while the valid outputs used about 1,000 characters per item. So the model most likely returned more than the 24 items that validation allowed (`MAX_ITEMS`), and the whole response was rejected. The backend logs only the output's length, so the exact reason was not recorded.
- The TypeScript code had the same limit, so this is not a Stage 1 regression. The prompt does not mention the limit, and the output schema has no `maxItems`.
- The user then sees "Photo analysis returned an invalid result. Try again with a clearer photo.", which does not help with a photo of too many items.
- The two long answers also took more than 20 s.
- In the valid outputs, some items were merged. `demo-duplicated-stuff-01.jpg` gave one item named "Wireless Earbuds and Keys", and in `demo-stuff-01.jpg` some boxes took in neighboring items.
- **Decided on 2026-09-24:** the item limit is gone, and validation drops a bad item instead of rejecting the whole response. Only an unusable item is bad, such as one without a name or with a box outside the image. Text is clipped, negative numbers become 0, and unknown enum values become the defaults. The request log counts the dropped items in `dropped_items`. The prompt and the output schema did not change.
- For the cost estimate, count about $0.01 per photo with a dozen items and $0.03 when the output runs long.

## Metrics

| Metric | Definition |
|--------|------------|
| Box score | Mean over the expected items of all runs of a model: the IoU of the item's match, or 0 for a missed item. So it is recall times the mean IoU of the matches. Extra boxes do not lower it, because an extra item is quick to delete. Precision counts them. |
| Detection recall / precision / F1 | Greedy one-to-one match of predicted to expected boxes, highest IoU first, with IoU ≥ 0.5. Counts are summed over all runs of a model. A failed run counts as a run that found nothing. |
| Category accuracy | Share of the matched items whose predicted category is accepted |
| Schema-valid rate | Share of the runs with a model answer that pass backend validation, i.e. no `invalid_model_output` |
| Failed runs | The runs that ended in an error, by error code |
| Dropped items | Items that validation dropped as bad, from `dropped_items` |
| Latency | Median and maximum over all runs |
| Cost | Mean `usage.cost` per run, failed runs included, and the total. A run without usage, such as a timeout, counts as free. OpenRouter still bills a timed-out call in full, so a model with timeouts costs more than this shows. |
| Description score | Mean over the matched items of all runs of a model. The [description judge](#description-judge) scores each item from 0 to 1. |

Merged or split items lower the box score and F1, because they do not match the expected boxes.

The descriptions matter most for search: [Stage 4](stage-4-search.md) embeds each item's name and `description` with a few shorter fields, and the description is most of that text. No metric scores the names, which are short. The author reads them by eye. *(Until 2026-09-27 an item had a one-sentence `description` and a `longDescription` of 3–6 sentences, and the judge scored both. The results below were made with them. Since then there is one `description` of 3–5 sentences, and the judge scores it.)*

### Description judge

The author decided on 2026-09-24 to score the descriptions with Jev against the golden descriptions.

- **The judge:** Jev, pinned as `typesafe/jev-1.13` so that the scores can be reproduced.
  - Jev generates no text. It answers typed questions about a JSON state with calibrated probabilities.
  - It runs on OpenRouter's Decisions API, `POST /api/alpha/decisions`, with the same key. So it adds no external service and needs no ADR.
- **The metric:** deepeval's `JevEval`, with an adapter of our own that calls OpenRouter through httpx. deepeval's own Jev client calls TypeSafe's API with a separate key. The adapter takes the key from `Settings`, and respx mocks it in the tests.
- **Input:** for each matched item, the state holds the model's `description` as `actual_output`, and the golden description as `expected_output`.
  - Jev sees no photo, so the golden stands in for it.
  - Unmatched items have no golden and are not judged. Recall already counts the misses.
- **Questions:**
  1. **Grounding**, with weight 2: a score on four levels, from "fabricated" to "fully supported". Does the golden support the visual details of the description? A detail that contradicts the golden, such as a wrong color, gives the worst level. Uses are left out, because the prompt asks for them and the golden holds none.
  2. **Coverage:** a score on four levels, from "none" to "all". How many of the golden's features does the description mention?
  3. **Specificity:** true or false. Does the description name features of this item, rather than phrases that fit any item of its kind?
- **Item score:** `JevEval`'s weighted mean. A score's value is its expected level over the top level, and a true-or-false question's value is the probability of true. So the item score is (2 × grounding + coverage + specificity) / 4.
- **Cost:** Jev charges $0.042 per million input tokens, and output is free. Judging about 1,200 items, from six models with three runs each, should cost a few cents.
- **Provisional:** Jev is in beta, the Decisions API is alpha, and no one has checked Jev's scores against a person's labels ([debt.md](../debt.md)). The author decided on 2026-09-24 not to check them, because they do not decide the model ([decision rule](#decision-rule-and-candidates)).
- **deepeval's side effects are off:**
  - On import, deepeval loads `.env` from the working directory into the environment, and it sends telemetry to PostHog. The judge sets `DEEPEVAL_DISABLE_DOTENV` and `DEEPEVAL_TELEMETRY_OPT_OUT` before it imports deepeval.
  - The tests disable deepeval's pytest plugin.

## Decision rule and candidates

On 2026-09-24, the author decided that the best model wins, with no thresholds, and that the boxes matter most. The author chose three of the five candidates, and agreed to the box score and the other two candidates, which an agent proposed.

- **The best model has the highest box score.** Boxes decide, because they are the slowest thing for the user to fix by hand. A poor name or description is quicker to fix, and could later be fixed by [recognizing that item again](../backlog.md#recognize-one-item-again).
- **No thresholds:**
  - A broken answer or a timeout counts as a run that found nothing, which lowers the box score. So the schema-valid rate and the latency need no limit of their own. Calls time out after 60 s, as in the app.
  - The [re-run](#outcome) of the models that timed out allows 120 s. If one of them wins and needs more than 60 s, the switch raises the app's timeouts too: `OPENROUTER_TIMEOUT_SECONDS` in the backend, and `RECOGNIZE_TIMEOUT_MS`, 75 s, in the frontend, which must stay the longer one.
  - Cost needs no limit either: by OpenRouter's list prices, the costliest candidate should cost about $0.06 per photo.
- **Tie-breakers:** cost, then latency.
- **Reported, but not deciding:** the other metrics, the description score included. The author reads the names and descriptions of the top two or three models in `metrics.json`.
- **Models:** the baseline, `google/gemini-3.5-flash-lite`, and five candidates. On OpenRouter, all six accept photos and a JSON schema.
  - chosen by the author: `openai/gpt-6-luna`, `openai/gpt-5.6-luna` and `deepseek/deepseek-v4.1-flash`
  - proposed by an agent, to reach the five candidates of the [acceptance criteria](#acceptance-criteria):
    - `google/gemini-3.8-flash`, Google's strongest Flash model. It shows whether a step up from the baseline pays, and the `box_2d` format is Gemini's own.
    - `google/gemma-4-31b-it`, the cheapest: an open model that third-party providers serve, mostly quantized to fp4
- **Reasoning:** the request sets no reasoning effort, so each model reasons at its OpenRouter default: minimal for the baseline, medium for the OpenAI models and Gemini 3.8 Flash, high for DeepSeek, and none for Gemma. The longer a model reasons, the likelier it is to miss the timeout on a photo of 30 or more items.
- **Cost:** by the list prices and 10,000–20,000 output tokens per photo, the eval should cost $0.5–1, and the judge a few cents.

## Harness

- It lives in `backend/evals/recognition/`:
  - `images/` and `cases/`: the photos and their ground truth
  - `scoring.py`: matching and the metrics
  - `run.py`: the command line, the run loop and the results
  - `judge.py`: the description judge
  - `results/`: the committed results
- It runs with:

  ```bash
  uv run python -m evals.recognition.run --models <id,id,…> --runs 3 --max-cost-usd 2
  uv run python -m evals.recognition.judge evals/recognition/results/<folder>
  ```

- **The author starts every paid run,** the judge's included. Agents build the harness, test it offline and hand over the commands, but never run them.
- It sends each stored photo as it is to `recognize_image()`, with an explicit `model` argument. **The model override exists only at the service layer.** The HTTP API has no model parameter.
- Only IDs from `model_catalog.py` are accepted.
- Calls run one at a time, with the app's timeout, `OPENROUTER_TIMEOUT_SECONDS`, unless the command sets a longer one. The summary records it. They go in rounds, and each round sends every photo to every model once, so a stopped eval leaves every model with about the same number of calls.
- **Cost cap:** once the spend reaches `--max-cost-usd`, the harness makes no further calls. The real spend can pass the cap by one call, and by every call that timed out. OpenRouter bills those in full, because it does not cancel a request that does not stream, but they report no usage.
- **Output:**
  - `results/<date>-<first 12 hex digits of the prompt hash>/` gets `summary.md`, a comparison table, and `metrics.json`, with every run. Both are committed.
  - For each returned item, a run keeps the name, the description, the category and the box, with `expected_label` and `iou`: the label of the ground-truth item it matched and the IoU of their boxes, or null. So the same item is easy to compare across models.
  - The prompt hash is a SHA-256 of the prompt text and the output schema, so results from different prompts are never compared silently. The harness never overwrites a results folder: another run of the same prompt on the same day gets a folder ending in `-2`, then `-3`.
  - The command prints the outcome, latency and cost of each call, never the model output.
- **The judge** is a separate command that reads a results folder. So a change to the golden or to the questions needs no new recognition run.
  - Before any call, it checks that every matched label is still in the cases.
  - It sends eight requests at a time, with the production timeout. A failed item is recorded with its error, and the others go on.
  - It writes `descriptions.json`, with every judged item, and `descriptions.md`, a table of the description scores, into the folder. Both are committed, and the judge refuses to overwrite them.
  - `descriptions.json` also records the judge's cost and tokens, the model IDs that OpenRouter served, and a SHA-256 of the questions and the golden descriptions. So scores from different questions or goldens are never compared silently.
  - The judge prints its progress and cost, never the descriptions.
- The scoring, the cases, the run loop and the judge have unit tests in the normal `pytest` run, with OpenRouter mocked. The eval itself never runs in `pytest`, because it costs money and needs the network.

## Procedure

1. The author reviews the ground truth, the golden descriptions included. The boxes need the closest look, because the box score decides: a golden box 10% too wide on each side caps even a perfect box at an IoU of 0.69.
2. The author agrees the [decision rule and the candidates](#decision-rule-and-candidates) **before** the run.
3. Run the baseline and the candidates together, with N = 3 runs:

   ```bash
   uv run python -m evals.recognition.run --models google/gemini-3.5-flash-lite,openai/gpt-6-luna,openai/gpt-5.6-luna,deepseek/deepseek-v4.1-flash,google/gemini-3.8-flash,google/gemma-4-31b-it --runs 3 --max-cost-usd 2
   ```

   Then run the judge on the results folder.
4. Optionally iterate on the prompt with the top two or three models. Each prompt change is its own commit with a new results folder, which the judge scores too. Update the golden prompt and request-body fixtures deliberately. *(Since 2026-09-27: `uv run pytest tests/test_recognition_parity.py --update-golden` regenerates them.)* *(Later that day, the snapshots went with the parity apparatus: a prompt change shows in the diff of `app/recognition/prompt.py`.)*
5. Write the model-choice ADR with the decision rule and the results table. It is provisional, because it rests on two photos, so [debt.md](../debt.md) gets an entry. If another model wins, switch the `RECOGNITION_MODEL` default in a separate commit, updating the request-body fixture if temperature support differs.

## Commit sequence

The steps build on the Stage 3a branch, which holds the bad-item rule that the eval measures. Each step is pushed when it is done.

1. Detail this plan.
2. Move the two photos to `backend/evals/recognition/images/`.
3. Pass the model to `recognize_image()` explicitly.
4. The two photos as the app uploads them, and their ground truth.
5. The harness and the scoring, with offline tests, and the eval in `backend/README.md` and `backend/AGENTS.md`.
6. The description judge: deepeval as a dev dependency, this plan, the golden descriptions, and the judge with offline tests.
7. **Author:** review the ground truth and the golden descriptions, agree the decision rule and the candidates, run the eval and the judge, and commit the results.
8. The model-choice ADR, and the default switch in its own commit if another model wins.

## Acceptance criteria

- The baseline and at least five candidate models are evaluated on the two photos, with N ≥ 3 runs, and the judge scores their descriptions.
- The model-choice ADR is accepted and names the model, the decision rule and the results.
- The default is the winning model, switched in its own commit if needed, and Stage 1's tests still pass.
- Any author with an OpenRouter key can reproduce the eval from a copy of `backend/` using `backend/README.md`.

## Outcome

Done on 2026-09-24, in the commit sequence above. No prompt change was tried (step 4 of the procedure).

- **The run:** the author ran the baseline and the five candidates, three runs per photo, and then the judge. By their own count, they cost $0.44 and $0.01. The real spend was higher, because the eval's count leaves out its 20 timed-out calls, which OpenRouter bills too. The [results](../../backend/evals/recognition/results/2026-09-24-c93aa50f8e84/summary.md) are committed.
- **The re-run:** the other four candidates timed out on half of their runs or more. So the author ran them again with `OPENROUTER_TIMEOUT_SECONDS=120`, and then the judge. The Gemini models were not run again: their slowest call took 56 s, so the longer timeout would not change their results. By their own count, the re-run cost $0.11 and the judge $0.01, leaving out the 8 calls that timed out. The [results](../../backend/evals/recognition/results/2026-09-24-c93aa50f8e84-2/summary.md) are committed.
- **The choice:** by the decision rule, the baseline won, with a box score of 0.953 against 0.944 for `google/gemini-3.8-flash`. With 120 s, `openai/gpt-6-luna` came third, with 0.856, and the other three scored 0.56 or less. So the default did not change ([ADR-0011](../adr/0011-gemini-flash-lite-recognition.md)).
- **The dimensions prompt:** on 2026-09-28 the prompt dropped the size and the volume estimate and asked only for the dimensions in centimeters. The author ran `google/gemini-3.5-flash-lite` on it, three runs per photo, and then the judge. Against the run of 2026-09-27 on the previous prompt ([results](../../backend/evals/recognition/results/2026-09-27-298afb3037ed/summary.md)), the box score went from 0.94 to 0.95, category accuracy from 98% to 99% and the median latency from 23.0 s to 21.9 s, and F1 stayed at 100%. The description score was 0.60 on 168 items, against 0.59 on 200: OpenRouter answered the judge with HTTP 503 or 520 for the other 33 items, after a first judge run that failed with HTTP 503 for 172 of the 201 items and whose output was deleted. By their own count, the run cost $0.12, and the two judge runs $0.0008 and $0.0046. The [results](../../backend/evals/recognition/results/2026-09-28-c39283f44bba/summary.md) are committed.
