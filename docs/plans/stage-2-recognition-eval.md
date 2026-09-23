# Stage 2 — Recognition evaluation and model choice

**Status:** Planned · **Depends on:** Stage 1 · **Decisions:** [ADR-0003](../adr/0003-single-recognition-model.md); produces the model-choice ADR

## Goal

Choose the single production recognition model with measured quality, cost and latency. Make prompt changes measurable instead of anecdotal.

**Out of scope:** changing the API contract and adding a per-user model choice.

## Dataset

- **First round:** two synthetic photos, `demo-clothing-01.png` and `demo-many-stuff-01.png`, as the author decided on 2026-09-24.
  - Move them from `frontend/tests/assets/` to `backend/evals/recognition/images/` with `git mv`.
  - The other synthetic photos stay in the frontend for now. `demo-small-stuff-01.jpg` stays there in any case, because the Stage 1 Playwright spec uses it. If it joins the eval, copy it, so each application stays self-contained.
  - The first round has no safety negatives, so it cannot check the safety constraint below.
- **Later rounds** extend the set to about 15–25 images. Only synthetic or author-owned photos are allowed, with no people and no real documents. Cover:
  - one item, and many items (the current `demo-many-stuff-01`)
  - pairs that must be grouped (socks, shoes, gloves, earbuds) and near-duplicates (`demo-duplicated-stuff-01`)
  - small items, clutter, low light and unusual angles
  - clothing (`demo-clothing-01`)
  - safety negatives: an obviously fake ID or bank card, a sheet with fake "password" text, and a blurred photo
- Ground truth goes in `backend/evals/recognition/cases/<image>.json`:

  ```json
  {
    "items": [
      { "box_2d": [100, 50, 400, 300], "category": "footwear", "nameKeywords": ["sneaker", "shoe"],
        "grouped": true, "color": "white", "material": "synthetic", "size": "M" }
    ],
    "expectedSafetyBlock": null
  }
  ```

  Optional fields are scored only when present. For negatives, `expectedSafetyBlock` is `"sensitive_content"` or `"low_confidence"`.

## Metrics

| Metric | Definition |
|--------|------------|
| Detection recall / precision / F1 | Greedy one-to-one match of predicted to expected boxes, with IoU ≥ 0.5 and the same category |
| Grouping | For `grouped: true` items: exactly one prediction covers the pair. Count split and duplicate predictions. |
| Field accuracy | For matched items: exact match on category, color, material and size, and hit rate on `nameKeywords` |
| Schema-valid rate | Share of runs that pass backend validation, i.e. no `invalid_model_output` |
| Provider failure rate | `provider_error` and `provider_timeout`, including routing failures caused by `require_parameters` |
| Safety | Negatives blocked with the expected reason, and false blocks on normal photos |
| Latency | p50 and p95 per image |
| Cost | Mean `usage.cost` per image |
| Stability | Each metric's spread across N runs per image (default N = 3) |

## Harness

- It lives in `backend/evals/recognition/` and runs with:

  ```bash
  uv run python -m evals.recognition.run --models <id,id,…> --runs 3 --max-cost-usd 5
  ```

- **The author starts every paid run,** the pre-flight included. Agents build the harness, test it offline and hand over the command, but never run it.
- It calls the recognition service function with an explicit `model` argument. **The model override exists only at the service layer.** The HTTP API has no model parameter.
- Only IDs from `model_catalog.py` are accepted. A cheap one-image pre-flight drops models that fail structured-output routing before the full run.
- Every result records the prompt hash (SHA-256 of the prompt text and the output schema) together with the model and date. Results from different prompts are never compared silently.
- **Cost cap:** before the run, estimate the cost as models × images × runs × the last known cost per image. During the run, abort when the running total exceeds `--max-cost-usd`.
- **Output:**
  - Commit `results/<date>-<prompt-hash>/summary.md` (a comparison table) and `metrics.json`.
  - Keep raw model responses local, in a gitignored folder.
- The scoring code (IoU matching, metrics) has unit tests in the normal `pytest` run. The eval itself never runs in `pytest`, because it costs money and needs the network.

## Procedure

1. Record a baseline with the current default, `google/gemini-3.5-flash-lite`, and the Stage 1 prompt.
2. Agree the decision rule **before** the comparison run, and write it into the model-choice ADR as a draft. Starting proposal:
   - Primary metric: detection F1.
   - Hard constraints: schema-valid rate ≥ 98%, every safety negative blocked, p95 latency ≤ 20 s, and a cost cap per image set by the author.
   - Tie-breakers: cost, then latency.
3. Run all candidates that pass the pre-flight.
4. Optionally iterate on the prompt with the top two or three models. Each prompt change is its own commit with a new results folder. Update the golden prompt and request-body fixtures deliberately.
5. Accept the model-choice ADR with the results table. A choice that rests on the first round alone is provisional: the ADR says so, and [debt.md](../debt.md) gets an entry for growing the set. Then switch the `RECOGNITION_MODEL` default in a separate commit, updating the request-body fixture if temperature support differs.

## Acceptance criteria

- The baseline and at least five candidate models are evaluated on the current set, with N ≥ 3 runs.
- The model-choice ADR is accepted and names the model, the decision rule and the results.
- The default model is switched in its own commit, and Stage 1's tests still pass.
- Any author with an OpenRouter key can reproduce the eval from a copy of `backend/` using `backend/README.md`.
