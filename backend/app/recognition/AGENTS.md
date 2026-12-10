# AGENTS.md — backend/app/recognition

The code map of `app/recognition/`, and the rule of its output. [backend/AGENTS.md](../../AGENTS.md) holds the backend's commands and rules, and this file never repeats them.

## Code map

- `app/recognition/`: `constants.py`, what only recognition needs beyond the catalog's vocabulary: the category hints of the prompt, the safety reasons, the box scale and the note counts, `MIN_NOTES` and `MAX_NOTES`; `prompt.py` and `output_schema.py`, what the model gets, with `build_recognition_prompt()`, the capture's prompt, and `build_before_you_buy_prompt()`, that of Before you buy, which asks for the things one could buy and the price on a tag, in the same output, both with the functions of each item, by the rule in `app/functions/prompt.py`; `validation.py`, `parse_recognition_response()`; `schemas.py`; `service.py`, `recognize_image()`, which takes the prompt, the capture's by default, and returns a `Recognition`, the items with their usage; `router.py`, `POST /api/recognize`, which returns the items with the recognition's usage.

## Rules

- **Recognition output:** `parse_recognition_response()` repairs what it can and drops only an unusable item, and `tests/test_recognition_validation.py` states the rules. A change to the prompt or the output schema is its own commit, and it gets a run of the recognition eval with the configured model, put beside the run before it with `evals.recognition.report --against`, as [testing.md](../../../docs/testing.md#recognition-eval) describes.
