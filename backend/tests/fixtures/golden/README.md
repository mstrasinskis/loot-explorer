# Golden fixtures

The parity tests compare the Python port against these outputs of the TypeScript code in `frontend/`.

- Never edit the files by hand. The one exception is the `backend` annotations in `service_cases.json`, which change only when the API contract changes on purpose.
- A deliberate change to the recognition code regenerates `prompt.txt`, `output_schema.json` and `request_body.json`, which are snapshots of the backend's own code, with `uv run pytest tests/test_recognition_parity.py --update-golden` in `backend/`, so the diff shows the change. It leaves `validation_cases.json` and `service_cases.json` as they are: `tests/test_recognition_parity.py` lists each case that the change alters, with the new expectation.
- The JSON files are pure ASCII. Every other character is written as a `\uXXXX` escape, so invisible ones such as U+FEFF stay visible.
- `backend/.gitattributes` turns off line-ending conversion for this directory, so `prompt.txt` stays byte-exact on every platform.

| File | Content |
|------|---------|
| `prompt.txt` | The prompt from `build_recognition_prompt()`, byte for byte, with no trailing newline |
| `output_schema.json` | `OUTPUT_SCHEMA`, in its source key order |
| `request_body.json` | The request body the backend sends. The image data URL is replaced by `<image data URL>`. |
| `request_headers.json` | The method, URL and headers the SDK sent. The key is replaced by `<api key>`. |
| `model_catalog.json` | The default model, and whether each model in `aiModels.ts` accepts `temperature` |
| `validation_cases.json` | `parseRecognitionResponse()` run on crafted model outputs |
| `service_cases.json` | `analyzeImage()` run on canned OpenRouter responses, with the expected backend response |
| `normalization_cases.json` | The item normalizers run on crafted values |

## Recognition fixtures

The TypeScript recognition code wrote every file except `normalization_cases.json` on 2026-09-24, before [Stage 1](../../../../docs/plans/stage-1-backend-recognition.md) moved recognition to the backend.

- The code ran as the app ran it, with `@openrouter/sdk` 1.3.20. A stub `fetch` captured each request and returned a canned response.
- `frontend/scripts/exportRecognitionGolden.mjs` generated the files, and commit 86c7086 added both. Step 10 of Stage 1 deleted the script together with the TypeScript code, so the TypeScript outputs can be regenerated only from a checkout of that commit.
- Since 2026-09-27, `prompt.txt`, `output_schema.json` and `request_body.json` are the backend's snapshots, regenerated as described above. The first regeneration removed the item orientation.

### `validation_cases.json`

Each case has a `name`, an input, and the `expected` outcome. The input is one of:

- `input`: the parsed model output, passed to `parseRecognitionResponse()` as is
- `text`: raw JSON text, for values that a parsed value cannot show, such as `1e400`, a 400-digit integer, `NaN` or duplicate keys. It went through `JSON.parse()` first.

`expected` is one of:

- `{"ok": true, "result": ...}`: the normalized output
- `{"ok": false, "stage": "json"}`: `JSON.parse()` rejected the text
- `{"ok": false, "stage": "validation", "error": "..."}`: validation failed with this message

### `service_cases.json`

Each case has:

- `response`: the canned OpenRouter response, with `status`, `headers`, and either a JSON `body` or a raw `body_text`
- `typescript`: what `analyzeImage()` did
  - `{"ok": true, "result": {"items": ..., "totalTokenCount": ..., "totalCents": ...}}` when it returned
  - `{"ok": false, "error": "..."}` with the message it threw
- `fetch_calls`: how many requests the SDK sent. It is 1 in every case, because the SDK never retries a 4XX response.
- `backend`: the response `POST /api/recognize` must give, written by hand from the plan's error table
  - `status`: the HTTP status
  - `code`: the `error.code`, on errors only
  - `billed`: on errors only, whether the error response carries `usage`
  - `usage`: present only as `null`, when a success response carries no usage. Otherwise a success's `usage.totalTokens` and `usage.costCents` equal `totalTokenCount` and `totalCents`.

#### Where the backend differs on purpose

The TypeScript code threw user-facing messages. The backend returns codes, and the frontend maps each code to a message (section 1.4 of the plan). A code can be finer than the old message: `unsupported_content` and `invalid_model_output` both map to the "invalid result" message. Two groups of cases change what the user sees:

- `no_choices`: TypeScript showed the "invalid result" message. The backend returns `provider_error`, as the plan's error table says, and the frontend shows its neutral fallback.
- The 4XX cases and the 200 responses with an unreadable body: TypeScript told the user to check their API key. The key now belongs to the server, so the backend returns `provider_error` and the frontend shows the neutral fallback.

#### Not covered

- **5XX responses and connection errors.** The SDK retried them with backoff for up to an hour, so a canned response could not end the call quickly. The backend does not retry them.
- **Timeouts and the checks before the request,** such as a missing key, a malformed data URL or an oversized image. The backend has its own checks for these.
- **The `user-agent` and `cookie` headers.** The SDK sent them only in Node, never in a browser.
- **The SDK's own response validation.** It rejects a 200 body without a `system_fingerprint` key. The canned bodies always include one, and the backend does not check it.

## `normalization_cases.json`

`frontend/scripts/exportNormalizationGolden.mjs` writes this file. It runs the normalizers in `frontend/src/itemStore.ts` and the domain files through Vite's SSR loader, as the app runs them. The script stays, because the frontend keeps normalizing on read: a change to a normalizer on either side regenerates the file, and updates the other side in the same commit.

```bash
node scripts/exportNormalizationGolden.mjs   # in frontend/
```

- `now`: what the script's stubbed `Date.now()` returned. `normalizeItem()` falls back to it for `lastEditedTime`.
- `cases`: each case has
  - `function`: the TypeScript function. `normalizeItem` is `normalizeItemForRead()`, which only calls it.
  - `name`: unique within the function
  - `args`: the arguments, only JSON values, because nothing else can reach the API
  - `expected`: the return value after `JSON.stringify()`. A key whose value was `undefined` is therefore absent.

The cases pin some behavior that is easy to get wrong:

- Values that are 0.01 from a usage frequency option in decimal fall on either side of the epsilon in floating point: 7.01 and 182.64 snap to an option, and 0.26 does not.
- `normalizeItem()` keeps keys it does not know. It leaves `size`, `purchaseDate` and `creationTime` as they are.
