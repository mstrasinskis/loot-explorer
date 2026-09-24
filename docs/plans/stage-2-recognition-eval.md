# Stage 2 — Recognition evaluation and model choice

**Status:** In progress · **Depends on:** Stage 1 · **Decisions:** [ADR-0003](../adr/0003-single-recognition-model.md); produces the model-choice ADR

## Goal

Choose the single production recognition model with measured quality, cost and latency. Make prompt changes measurable instead of anecdotal.

**Out of scope:** changing the API contract and adding a per-user model choice.

## Dataset

- **First round:** two synthetic photos, `demo-clothing-01.png` and `demo-many-stuff-01.png`, as the author decided on 2026-09-24.
  - They move from `frontend/tests/assets/` to `backend/evals/recognition/images/` with `git mv`.
  - The other synthetic photos stay in the frontend for now. `demo-small-stuff-01.jpg` stays there in any case, because the Stage 1 Playwright spec uses it. If it joins the eval, copy it, so each application stays self-contained.
  - The first round has no safety negatives, so it cannot check the safety constraint below.
- **Later rounds** extend the set to about 15–25 images. Only synthetic or author-owned photos are allowed, with no people and no real documents. Cover:
  - one item, and many items (the current `demo-many-stuff-01`)
  - pairs that must be grouped (socks, shoes, gloves, earbuds) and near-duplicates (`demo-duplicated-stuff-01`)
  - small items, clutter, low light and unusual angles
  - clothing (`demo-clothing-01`)
  - safety negatives: an obviously fake ID or bank card, a sheet with fake "password" text, and a blurred photo
- Ground truth goes in `backend/evals/recognition/cases/<image name without extension>.json`:

  ```json
  {
    "items": [
      { "label": "White sneakers", "box_2d": [790, 15, 945, 100], "category": "footwear",
        "nameKeywords": ["sneaker", "shoe", "trainer"], "grouped": true, "color": "white",
        "material": ["leather", "synthetic"], "size": "M" }
    ],
    "expectedSafetyBlock": null
  }
  ```

  - `box_2d` is `[ymin, xmin, ymax, xmax]` on the 0–1000 scale, like the model output.
  - `label` is for people and is never scored.
  - `category` is required. `color`, `material`, `size` and `nameKeywords` are optional, and each is scored only when present.
  - `category`, `color`, `material` and `size` take one value, or a list of values that all count as correct. Lists cover the items the prompt's definitions leave open, such as leggings, which are clothing or sportswear.
  - `nameKeywords` are lowercase. A predicted name scores when it contains one of them.
  - `grouped: true` marks a pair or a set that the prompt asks to return as one item.
  - For negatives, `items` is empty and `expectedSafetyBlock` is `"sensitive_content"` or `"low_confidence"`.
- An agent drafts the ground truth from the photos. The author reviews it before the baseline run.

## Stage 1 smoke test

On 2026-09-24, the Stage 1 smoke test sent each synthetic photo once through the app, with the Stage 1 prompt and `google/gemini-3.5-flash-lite`. The app resized each photo to about 120 KB before the upload.

| Photo | Result | Prompt / completion tokens | Cost (USD) | Backend latency |
|-------|--------|----------------------------|-----------:|----------------:|
| `demo-stuff-01.jpg` | 11 items | 3,297 / 3,161 | 0.0089 | 9.6 s |
| `demo-duplicated-stuff-01.jpg` | 9 items | 3,297 / 2,609 | 0.0075 | 8.2 s |
| `demo-many-stuff-01.png` | `invalid_model_output` | 3,315 / 9,024 | 0.0236 | 24.0 s |
| `demo-clothing-01.png` | `invalid_model_output` | 3,315 / 10,763 | 0.0279 | 30.0 s |

- **Both first-round photos failed validation.** Their outputs were 33,775 and 37,889 characters long, while the valid outputs used about 1,000 characters per item. So the model most likely returned more than the 24 items that validation allowed (`MAX_ITEMS`), and the whole response was rejected. The backend logs only the output's length, so the exact reason was not recorded.
- The TypeScript code had the same limit, so this is not a Stage 1 regression. The prompt does not mention the limit, and the output schema has no `maxItems`.
- The user then sees "Photo analysis returned an invalid result. Try again with a clearer photo.", which does not help with a photo of too many items.
- The two long answers also exceed the proposed p95 latency limit of 20 s.
- The valid outputs show what the grouping metric is for. `demo-duplicated-stuff-01.jpg` gave one item named "Wireless Earbuds and Keys", and in `demo-stuff-01.jpg` some boxes took in neighboring items.
- **Decided on 2026-09-24:** the item limit is gone, and validation drops a bad item instead of rejecting the whole response. Only an unusable item is bad, such as one without a name or with a box outside the image. Text is clipped, negative numbers become 0, and unknown enum values become the defaults. The request log counts the dropped items in `dropped_items`. The prompt and the output schema did not change.
- For the cost estimate, count about $0.01 per photo with a dozen items and $0.03 when the output runs long.

## Metrics

| Metric | Definition |
|--------|------------|
| Detection recall / precision / F1 | Greedy one-to-one match of predicted to expected boxes, highest IoU first, with IoU ≥ 0.5 and an accepted category. Counts are summed over all runs of a model. A run that fails counts as a run that found nothing. |
| Grouping | For `grouped: true` items. A prediction lies inside the item when at least half of its area does. **Grouped:** the item's match by box is the only prediction inside it. **Split:** no match, and two or more predictions inside. **Duplicate:** a match, and other predictions inside. |
| Field accuracy | For items matched by box alone (IoU ≥ 0.5, any category): the share of accepted values for category, color, material and size, and the share of names that contain one of the `nameKeywords`, ignoring case |
| Schema-valid rate | Share of the runs with a model answer that pass backend validation, i.e. no `invalid_model_output` |
| Dropped items | Items that validation dropped as bad, from `dropped_items` |
| Provider failure rate | `provider_error` and `provider_timeout`, including routing failures caused by `require_parameters` |
| Safety | Negatives blocked with the expected reason, and false blocks on normal photos |
| Latency | p50 and p95 over all runs, by the nearest-rank method |
| Cost | Mean `usage.cost` per run, failed runs included |
| Stability | For each image, the lowest and the highest F1 across its N runs (default N = 3) |

## Harness

- It lives in `backend/evals/recognition/`:
  - `images/` and `cases/`: the photos and their ground truth
  - `cases.py`: loads and checks the cases
  - `scoring.py`: matching and the metrics
  - `run.py`: the command line and the run loop
  - `report.py`: writes `summary.md` and `metrics.json`
  - `results/`: the committed results. `raw/`: the raw responses, gitignored.
- It runs with:

  ```bash
  uv run python -m evals.recognition.run --models <id,id,…> --runs 3 --max-cost-usd 5
  ```

- **The author starts every paid run,** the pre-flight included. Agents build the harness, test it offline and hand over the command, but never run it.
- It prepares each photo like the app's `resizeImage()`: EXIF orientation applied, the longer side scaled down to at most 1024 px, then JPEG at quality 80. It uses Pillow, a dev dependency until Stage 3a makes it a runtime one.
- It calls `recognize_image()` with an explicit `model` argument. **The model override exists only at the service layer.** The HTTP API has no model parameter.
- Only IDs from `model_catalog.py` are accepted.
- Calls run one at a time, with the production timeout `OPENROUTER_TIMEOUT_SECONDS`. They go in rounds, and each round sends one image to every model. An early stop thus leaves every model with the same number of calls, and changes in provider load spread over all models.
- **Pre-flight:** the first round. A model that fails it with `provider_error` or `provider_timeout`, such as a structured-output routing failure, is dropped, and the summary lists it with the error. The other pre-flight answers count as the first run of the first image.
- Every result records the prompt hash, a SHA-256 of the prompt text and the output schema, together with the model and date. Results from different prompts are never compared silently.
- **Cost cap:** after the pre-flight, the harness estimates the cost of the remaining calls from each model's pre-flight cost. It stops if the spend plus the estimate exceeds `--max-cost-usd`. Before each later call, it stops if the spend plus that model's pre-flight cost would exceed the cap. A stopped run still writes its results, marked as incomplete.
- **Output:**
  - Commit `results/<date>-<first 12 hex digits of the prompt hash>/` with `summary.md` (the comparison tables) and `metrics.json`. A second run on the same day with the same prompt gets a `-2` suffix, and so on.
  - The raw OpenRouter responses stay local, in the gitignored `raw/`.
  - The command prints the outcome, latency and cost of each call, never the model output.
- The case checks, the scoring and the run loop have unit tests in the normal `pytest` run, with OpenRouter mocked. The eval itself never runs in `pytest`, because it costs money and needs the network.

## Procedure

1. Record a baseline with the current default, `google/gemini-3.5-flash-lite`, and the Stage 1 prompt.
2. Agree the decision rule **before** the comparison run, and write it into the model-choice ADR as a draft. Starting proposal:
   - Primary metric: detection F1.
   - Hard constraints: schema-valid rate ≥ 98%, every safety negative blocked, p95 latency ≤ 20 s, and a cost cap per image set by the author.
   - Tie-breakers: cost, then latency.
3. Run all candidates that pass the pre-flight, together with the baseline, so that one results folder compares them under the same conditions.
4. Optionally iterate on the prompt with the top two or three models. Each prompt change is its own commit with a new results folder. Update the golden prompt and request-body fixtures deliberately.
5. Accept the model-choice ADR with the results table. A choice that rests on the first round alone is provisional: the ADR says so, and [debt.md](../debt.md) gets an entry for growing the set. Then switch the `RECOGNITION_MODEL` default in a separate commit, updating the request-body fixture if temperature support differs.

## Commit sequence

The steps build on the Stage 3a branch, which holds the bad-item rule that the eval measures. Each step is pushed when it is done.

1. Detail this plan.
2. Move the two first-round photos to `backend/evals/recognition/images/`.
3. Pass the model to `recognize_image()` explicitly.
4. The case format and the scoring, with unit tests.
5. Ground truth drafts for the two photos.
6. The harness: photo preparation, pre-flight, cost cap and results, with offline tests. Pillow as a dev dependency, and the eval in `backend/README.md` and `backend/AGENTS.md`.
7. The model-choice ADR as a draft, with the proposed decision rule.
8. **Author:** review the ground truth, run the baseline, and commit its results.
9. **Author:** agree the decision rule and the candidates. The ADR draft records them.
10. **Author:** run the comparison, and commit its results.
11. Accept the ADR, and switch the default in its own commit.

## Acceptance criteria

- The baseline and at least five candidate models are evaluated on the current set, with N ≥ 3 runs.
- The model-choice ADR is accepted and names the model, the decision rule and the results.
- The default model is switched in its own commit, and Stage 1's tests still pass.
- Any author with an OpenRouter key can reproduce the eval from a copy of `backend/` using `backend/README.md`.
