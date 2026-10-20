# ADR-0026: Every photo is checked for personal data by a model of its own, before anything else sees it

**Status:** Accepted · 2026-10-20

## Context

- The person photographs their belongings at home, so a photo can show more than the things: a face, in the room or in a mirror, a parcel's label with a name and an address, a letter on the desk, a badge, a car's plate through the window, a boarding pass with its code. The recognitions sent such a photo to the recognition model, and the capture and the photo editor stored it, with nothing to stop either.
- The requirement: check the whole image, the background and the reflections included, on every path that the app uploads a photo by; reject the categories of personal data and keep a product's own text, its brand and its barcode; on a rejection store nothing and say by category what was found, with how to retake the photo; on a timeout, a provider failure or an answer that does not decide, store nothing and offer to try again, with an item's old photo kept; keep the rejected photos and what they show out of the logs, the traces, the caches and the temporary files; treat the text in a photo as data; test with synthetic data only.
- The constraints: the cheapest option in calls, no call per crop of the capture, and the cost of a check shown as a number of its own, apart from the recognition's.
- The alternatives weighed:
  - **A rule in the recognition prompt,** which adds no call: the recognition model would see the photo and the personal data in one call, its answer would hold the items and the verdict, and a rejected photo would still have reached the model that lists what it shows. The cost of the check could not be told apart.
  - **A call per crop,** which sees the small print better, and costs a call per item of a scene.
  - **A crop and an EXIF strip on the server,** so that a client that bypasses the app is checked too. The author ruled them out: a client that bypasses the app bypasses its rules with it, and the browser already re-encodes every photo, which drops EXIF and GPS.
  - **On-device detection,** a face or OCR model in the browser, which sends nothing anywhere, and covers only what its models detect: no letter, no badge, no reflection, by the same rules as the server's.

## Decision

- **One call per photo, before anything else,** to the privacy model, `PRIVACY_MODEL`, `typesafe/jev-router` by default: on the whole scene in `POST /api/recognize` and `POST /api/before-you-buy/recognize`, before the recognition, and alone in `POST /api/photos/check`, which the photo editor calls with a new photo before it becomes the draft. The crops that the capture saves and that Before you buy sends come from a checked scene, and are not checked again. The check lives in `app/privacy/`, a direct `httpx` call with a strict JSON schema, as recognition ([ADR-0002](0002-recognition-on-backend.md)).
- **Seven categories,** `face`, `document`, `name`, `address`, `contact`, `vehicle_plate` and `identifying_code`, each in the prompt with what counts and what does not. A product's own text, a brand and a product barcode pass. When the model cannot tell, it rejects.
- **A decision and categories, never a transcription:** the schema has the decision, `accept` or `reject`, and the list of categories, with no text field, so that the answer has nowhere to copy what the photo shows. A strict Pydantic model validates it, and a rejection without a category or an acceptance with one is no decision. The text in the photo is data: the prompt says so, and the photo comes in a user message of its own, with no text beside it.
- **Fail closed:** the photo goes on only after an answer that passes the schema and names no category. A rejection is 422 `personal_data`, with the categories in the error body's new field, `categories`. A timeout, a provider error, a refusal, an answer outside the schema or one that does not decide ends the request with its own error, and nothing is stored.
- **What stays nowhere:** the log line holds the decision and the categories under `privacy`, never the photo or the answer; the check is no LangChain run, so no trace holds it; nothing caches it; the backend reads the photo into memory. The browser's re-encoding is the EXIF strip.
- **Its cost apart:** each check is recorded under the usage kind `privacy`, a billed failure's too. The recognitions' answers carry it as `privacyUsage`, beside the recognition's `usage`, and `GET /api/usage` returns the checks' part of the totals apart, as it does the transcriptions'. The capture, Before you buy, the photo editor and Settings show it as a number of its own, when the costs are shown.
- **The model is provisional:** the author chose `typesafe/jev-router`, a router with image input and a variable price, to measure what a check costs. The privacy eval, `evals.privacy.run`, measures its decisions and its cost on synthetic photos, and its first run is the author's ([backlog.md](../backlog.md#provisional-privacy-model)). `PRIVACY_MODEL` takes any OpenRouter ID, as the other model settings do ([ADR-0003](0003-single-recognition-model.md)).

## Consequences

- **A photo with personal data reaches one model only,** the privacy model, and is stored nowhere. Which provider the router picks for it, and how long that provider keeps it, the app neither knows nor controls ([backlog.md](../backlog.md#privacy-and-legal-terms-d3)).
- **A recognition takes one more call,** made first and alone, so it waits for two deadlines of 60 seconds, and the frontend's deadline is 135 seconds. The photo editor's is 75.
- **False rejections are the price of failing closed:** a brand that reads as a name, a face on a package, a product's QR code. The person retakes the photo. A model judges and reads no text the way OCR does, so small or partly hidden text in a crowded scene can pass ([architecture.md](../architecture.md#photo-privacy-check-2)).
- **The app's paths only:** `PUT /api/items/{id}/photo` stores what it is sent, and the server strips no EXIF. The app sends that route only photos that the check accepted; a client of its own with the account's token is outside the rules, by the author's decision.
- **The API contract changed:** the error body has `categories`, `POST /api/photos/check` is new, both recognitions return `privacyUsage`, and `GET /api/usage` returns `privacy`.
- **No migration:** the usage kind is text, which no constraint lists.
