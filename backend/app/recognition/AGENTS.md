# AGENTS.md — backend/app/recognition

The code map of `app/recognition/`, and the rule of its output. [backend/AGENTS.md](../../AGENTS.md) holds the backend's commands and rules, and this file never repeats them.

## Code map

- `app/recognition/`: the recognition of a photo, `POST /api/recognize`, through `recognize_image()` in `service.py`. `prompt.py` and `output_schema.py` are what the model gets: `build_recognition_prompt()` for the capture, and `build_before_you_buy_prompt()`, which asks for things to buy and a tag's price in the same output. Both ask for the functions by the rule in `app/functions/prompt.py`. `constants.py` holds what only recognition needs beyond the catalog's vocabulary.

## Rules

- **Recognition output:** `parse_recognition_response()` in `validation.py` repairs what it can and drops only an unusable item; `tests/test_recognition_validation.py` states the rules. A change to the prompt or the output schema is its own commit, with a run of the recognition eval on the configured model, compared with the run before it through `evals.recognition.report --against`, as [testing.md](../../../docs/testing.md#recognition-eval) describes.
