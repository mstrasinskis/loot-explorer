# Stage 2 — Recognition evaluation and model choice

**Status:** In progress · **Depends on:** Stage 1 · **Decisions:** [ADR-0003](../adr/0003-single-recognition-model.md); produces the model-choice ADR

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
      { "label": "White sneakers", "box_2d": [802, 17, 935, 99], "category": "footwear" },
      { "label": "Black leggings", "box_2d": [504, 471, 789, 550], "category": ["clothing", "sports"] }
    ]
  }
  ```

  - `box_2d` is `[ymin, xmin, ymax, xmax]` on the 0–1000 scale, like the model output.
  - `label` is for people and is never scored.
  - `category` is one value, or a list of values that all count as correct, for items the prompt's category hints leave open.
  - A pair, such as shoes or gloves, is one item, as the prompt asks.
- An agent drafts the ground truth from the photos. The author reviews it before the first run.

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
| Detection recall / precision / F1 | Greedy one-to-one match of predicted to expected boxes, highest IoU first, with IoU ≥ 0.5. Counts are summed over all runs of a model. A failed run counts as a run that found nothing. |
| Category accuracy | Share of the matched items whose predicted category is accepted |
| Schema-valid rate | Share of the runs with a model answer that pass backend validation, i.e. no `invalid_model_output` |
| Failed runs | The runs that ended in an error, by error code |
| Dropped items | Items that validation dropped as bad, from `dropped_items` |
| Latency | Median and maximum over all runs |
| Cost | Mean `usage.cost` per run, failed runs included, and the total. A run without usage, such as a timeout, counts as free. |

Merged or split items cost F1, because they do not match the expected boxes.

No metric scores the names or descriptions, because free text has no reliable automatic check. The author reads those of the top models by eye instead, as decided on 2026-09-24. They matter for search: [Stage 4](stage-4-search.md) embeds each item's name, `description` and `longDescription` with a few shorter fields, and `longDescription` is most of that text.

## Harness

- It lives in `backend/evals/recognition/`:
  - `images/` and `cases/`: the photos and their ground truth
  - `scoring.py`: matching and the metrics
  - `run.py`: the command line, the run loop and the results
  - `results/`: the committed results
- It runs with:

  ```bash
  uv run python -m evals.recognition.run --models <id,id,…> --runs 3 --max-cost-usd 2
  ```

- **The author starts every paid run.** Agents build the harness, test it offline and hand over the command, but never run it.
- It sends each stored photo as it is to `recognize_image()`, with an explicit `model` argument. **The model override exists only at the service layer.** The HTTP API has no model parameter.
- Only IDs from `model_catalog.py` are accepted.
- Calls run one at a time, with the production timeout `OPENROUTER_TIMEOUT_SECONDS`. They go in rounds, and each round sends every photo to every model once, so a stopped eval leaves every model with about the same number of calls.
- **Cost cap:** once the spend reaches `--max-cost-usd`, the harness makes no further calls. It can overshoot the cap by one call.
- **Output:**
  - `results/<date>-<first 12 hex digits of the prompt hash>/` gets `summary.md`, a comparison table, and `metrics.json`, with every run. Both are committed.
  - For each returned item, a run keeps the name, both descriptions, the category and the box, and `expected_label`: the label of the ground-truth item it matched, or null. So the same item is easy to compare across models.
  - The prompt hash is a SHA-256 of the prompt text and the output schema, so results from different prompts are never compared silently. The harness refuses to overwrite an existing results folder.
  - The command prints the outcome, latency and cost of each call, never the model output.
- The scoring, the cases and the run loop have unit tests in the normal `pytest` run, with OpenRouter mocked. The eval itself never runs in `pytest`, because it costs money and needs the network.

## Procedure

1. The author reviews the ground truth.
2. The author agrees the decision rule and picks the candidates **before** the run. Starting proposal:
   - Primary metric: detection F1.
   - Hard constraints: schema-valid rate ≥ 98%, a latency limit, and a cost cap per photo. The author sets both limits. The Stage 1 smoke test took 24 and 30 s on these photos.
   - Tie-breakers: cost, then latency.
   - Check by eye: the author reads the names and descriptions of the top two or three models in `metrics.json`.
3. Run the baseline, `google/gemini-3.5-flash-lite`, and the candidates together, with N = 3 runs.
4. Optionally iterate on the prompt with the top two or three models. Each prompt change is its own commit with a new results folder. Update the golden prompt and request-body fixtures deliberately.
5. Write the model-choice ADR with the decision rule and the results table. It is provisional, because it rests on two photos, so [debt.md](../debt.md) gets an entry. Then switch the `RECOGNITION_MODEL` default in a separate commit, updating the request-body fixture if temperature support differs.

## Commit sequence

The steps build on the Stage 3a branch, which holds the bad-item rule that the eval measures. Each step is pushed when it is done.

1. Detail this plan.
2. Move the two photos to `backend/evals/recognition/images/`.
3. Pass the model to `recognize_image()` explicitly.
4. The two photos as the app uploads them, and their ground truth.
5. The harness and the scoring, with offline tests, and the eval in `backend/README.md` and `backend/AGENTS.md`.
6. **Author:** review the ground truth, agree the decision rule and the candidates, run the eval, and commit the results.
7. The model-choice ADR, and the default switch in its own commit.

## Acceptance criteria

- The baseline and at least five candidate models are evaluated on the two photos, with N ≥ 3 runs.
- The model-choice ADR is accepted and names the model, the decision rule and the results.
- The default model is switched in its own commit, and Stage 1's tests still pass.
- Any author with an OpenRouter key can reproduce the eval from a copy of `backend/` using `backend/README.md`.
