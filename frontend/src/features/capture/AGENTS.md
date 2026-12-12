# AGENTS.md — frontend/src/features/capture

The code map of `src/features/capture/`. [frontend/AGENTS.md](../../../AGENTS.md) holds the frontend's commands and rules, and this file never repeats them.

## Code map

- `CaptureButton.tsx`: the camera beside the chat's composer and on the catalog page, which takes a photo and opens the capture review with it.
- `CapturePreview.tsx` and `preview/`: the capture review at `/capture`, a row per recognized item (`PendingItemRow`), the possible duplicates (`NeedsALookPanel`) and the foot bar (`CaptureFootBar`), which the photo of Before you buy shares.
  - The duplicate check, `POST /api/items/duplicates`, is off while the review saves, because each save refreshes the item queries and the check would repeat its billed call.
  - The history entry carries the photo resized in `location.state`, and a new photo taken on the page replaces the entry. Once the photo has its answer, a `navigate` that replaces the entry adds the answer, the found items with their cost or the text of an answer about the photo. Going back to the entry or reloading it builds the rows from that answer, after the catalog has loaded, and sends the photo to no model. The rows show as found, without the person's changes.
  - The photo as taken never goes into the history: WebKit allows a page 64 MB of history state in all, which going back frees none of, and after a few such photos React Router loaded `/capture` anew without its state. `readTakenPhoto()` in `src/utils/capturePhoto.ts` keeps the last one in memory, and the rows are cut from it through `photoAsTaken()`, or from the resized photo once the page has reloaded or another photo was taken.
  - A browser may refuse a state that large, and then the entry keeps its photo alone. A failure that is no answer about the photo is not kept, so a reload tries again.
  - Saving returns to the chat with the saved items in `location.state`, from `homeLocationState()` in `src/routes.ts`, and with what the capture cost: the recognition of each photo of the review, a kept answer's included, and each duplicate check that the server answered, through `useDuplicateCheck()`'s `onBilled`. The saved items' embeddings run after the save's answer, so the sum leaves them to Settings' statistics. Cancelling returns with nothing. Both replace the review's entry, so going back never shows the saved things as found ones again.
- `recognitionApi.ts`: `analyzeImage()`, `POST /api/recognize`. Its deadline is longer than the backend's deadline for OpenRouter, so the backend's 504 arrives first.
