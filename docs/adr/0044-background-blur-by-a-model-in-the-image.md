# ADR-0044: A person blurs the background of an item's photo, with a model that runs in the image

**Status:** Accepted · 2026-12-13 · Updated 2026-12-14

It adds a model to the image, a setting and a worker process. It also raises the archive's version ([ADR-0033](0033-one-image-with-sqlite.md)). No external service comes with it: the photos never leave the instance for it.

## Context

- **An item's photo shows its neighbours.** The capture review cuts each item from the photo by its box, a square with a fifth of its side around it (`cropImage` in `frontend/src/utils/imageUtils.ts`). The square holds whatever else lay there: the floor, a neighbour's sleeve, the next shoe. The photo is the item's record, so a model that repaints the item is out. What can change is how much the rest of the square draws the eye.
- **What was measured, on 2026-12-13:**
  - **An outline from OpenRouter.** Asked inside the recognition's call, the outline came coarse, 8 to 13 points, and often beside the item. Asked in a call of its own for each crop, it came with 36 to 60 points for about $0.002 an item. The blur around it still looked wrong to the author: a polygon has no holes, so the floor inside a bag's strap stays sharp, and edges were cut. OpenRouter offers no model that removes a background.
  - **IS-Net, a salient-object model,** `isnet-general-use` under Apache-2.0, in onnxruntime on the CPU, with the memory arena and the memory pattern off. At its input of 1024 px it took 1.6 s an item on a Railway service with 2 vCPU of an AMD EPYC, and peaked at 0.78 GB.
  - **The same model at smaller inputs.** The ONNX export froze the target sizes of its 39 resizes for 1024. Scaling those sizes runs the same weights at 768, 640, 512 and 384 px, with no new export. On a Mac M3 with two threads, over 23 crops cut as the app cuts them:

    | Input | Peak | An item | Edges |
    |---|---|---|---|
    | 1024 px | 0.95–1.0 GB | 1.95 s | the reference, with misses of its own |
    | 768 px | 0.66 GB | 1.14 s | as at 1024, better on some items |
    | 640 px | 0.56 GB | 0.77 s | takes in neighbours more often |
    | 512 px | 0.43 GB | 0.50 s | neighbours on most items |

    About 0.28 GB of each peak is Python and the weights, whatever the input. The Mac reads high: at 1024 px it showed 0.95 GB where Railway showed 0.78 GB.
  - **Smaller is not better below 768 px.** The smaller the input, the more of the scene the model takes for the main object. The crops are small anyway, 106 to 433 px, because the app shrinks the photo to 1024 px before it cuts them.
  - **What every size misses:** a neighbour that reaches into the item's box, and an item that matches its floor, such as beige shorts on light wood, which no size found.
  - **Other models:** U²-Net small lost a hair dryer's nozzle. BiRefNet lite needed more than 7 GB, and SAM 2.1 tiny more than 850 MB. BRIA's RMBG-2.0 is under CC BY-NC, which the AGPL rules out.
- **What a host costs with it** (prices read on 2026-12-13):
  - **Railway** bills memory by the second. A model loaded only while it works costs about $0.03 for a thousand items on Hobby, whose limit is 48 GB a service. The Free Trial caps a service at 1 GB, and Free at 0.5 GB.
  - **Render** bills by the instance. The app alone runs on the 512 MB instance at $7 a month, and with the model it needs the 2 GB instance at $25.
- **A model that runs by itself would spend memory and time on photos that nobody looks at,** and would change a record without the person's word. The author wants it run by hand, on an item or on every kept item of a review.

## Decision

- **The person runs it, never the app.** *Blur background* is offered wherever an item's photo can be edited, until that photo is blurred. Nothing blurs a photo by itself, not even the capture or an import.
- **The model is IS-Net `isnet-general-use`, run by onnxruntime on the CPU, inside the image.**
  - The image's build downloads the weights from rembg's GitHub release and checks their SHA-256 (`60920e99…`). It writes them once, 176 MB, beside a small graph of 2.6 MB for each input that the setting offers, each graph with its resize sizes scaled.
  - The `onnx` package, Apache-2.0, does that rewrite in the build stage and stays out of the final image. onnxruntime, MIT, joins the backend's dependencies.
  - In development, a command downloads and rewrites them into a folder that git ignores.
- **The setting `BACKGROUND_BLUR_MODEL` chooses the input, or turns the feature off.** Its default is `isnet-768`. The comments of `.env.example` and the page in `docs/settings.md` list the choices with the memory that each needs. The figures below were measured on Linux, in Docker with two CPUs of the Mac M3, over the same 23 crops, beside the server's own 0.16 GB:

  | Value | The worker's peak | An item on 2 CPUs | The instance's memory, the app included |
  |---|---|---|---|
  | `isnet-1024` | about 0.76 GB | about 2.1 s | 1.5 GB |
  | `isnet-768` (default) | about 0.57 GB | about 1.1 s | 1 GB |
  | `isnet-640` | about 0.48 GB | about 0.8 s, with more neighbours | 1 GB |
  | `off` | none | none | 512 MB |

  The image itself, capped at 1 GB and two CPUs, ran the 23 crops through `POST /api/background-blur`: at `isnet-768` the container peaked at 0.52 GB with the weights in the page cache and at 0.89 GB with the cache dropped first, and `isnet-1024` reached the cap, where the kernel took back cache and killed nothing. The worker maps the weights' file rather than copying it, so an idle worker holds about 0.07 GB of its own.

  The start refuses any other value. With `off`, no screen shows the buttons, and the API answers 404 to the blur's routes. The health check's `backgroundBlur` tells the screens which.
- **One worker process runs the model, one item at a time.**
  - The first request starts the worker. The worker loads the graph with the arena and the memory pattern off, and exits after a minute without work, so the memory goes back to the system.
  - Requests wait their turn. No database transaction stays open during a run.
  - A worker that ends unexpectedly stays in the database as a stop, so that a setting too large for the host shows, after a restart too. These are a worker that the system stopped, -9 when Linux stopped it for want of memory, and one that still ran when the whole server stopped, which the next start finds. The log says each stop with what to change, and the health check gives their count and the last. A photo whose worker the system stopped gets 503 `out_of_memory`, whose text tells the person that the server ran out of memory.
- **What a run does:**
  1. It makes the item's mask on the crop.
  2. Given the item's box, it cuts the mask to the box with a soft margin. The capture review knows the box, and a stored item does not.
  3. It blurs and slightly lightens everything outside the mask, with a feathered edge.
  4. It encodes the result as `PUT /api/items/{id}/photo` encodes a photo.

  A mask that covers almost nothing of the box is answered 422 `nothing_found`. The photo stays as it was, and the screen says *Couldn't find the item on the photo.*
- **The blurred photo becomes the item's photo, and the original stays beside it until it is restored.**
  - The item's row gets a nullable `original_photo_file`, a file in `photos/` like the photo. The thumbnail comes from the blurred photo.
  - *Restore original* puts the original back and deletes the blurred file.
  - Replacing the photo deletes both. The editor rotates the original, and saving a rotation drops the blur.
  - Deleting the item or the account deletes both files. The start's sweep counts both columns ([ADR-0041](0041-photos-deleted-after-the-commit.md)).
- **The routes:**
  - `POST /api/background-blur` takes a photo, and optionally the item's box within it. It answers the photo blurred and stores nothing. The capture review uses it before the save, and the save sends the blurred photo with its original, as the field `original` of `PUT /api/items/{id}/photo`.
  - `POST /api/items/{id}/photo/background-blur` blurs a stored item's photo. `DELETE` on the same route restores the original.
  - `GET /api/items/{id}/original-photo` answers the original, which the photo's editor turns. Unlike the photo and the thumbnail, it takes the client header: only the editor asks for it, never an `<img>`.
- **The archive carries the original** beside the photo as `originalPhoto`. An older release refuses an unknown field, so `VERSION` becomes 3, and an import reads 1, 2 and 3.
- **The item's card:**
  - A round button with the icon `Focus` on the photo's lower right corner, named *Blur background*. While it runs a spinner takes the icon's place, and once the photo is blurred, a pressed state of it is named *Restore original*.
  - The photo's editor offers it beside its rotations with its text: *Blur background*, *Blurring…* while it runs, and *Restore original*.
  - Neither shows without a photo or with the setting `off`.
- **The capture review, one row:**
  - A round button with the icon `Focus` on the thumbnail's upper right corner, the size of the quantity's badge, labelled *Blur background*. Once the photo is blurred, a pressed state of it labelled *Restore original*.
  - It shows only on a row that is kept, has a photo and is not running.
- **The capture review, every kept row:**
  - An outline button, *Blur backgrounds*, at the right end of a line above the list, which has no heading of its own. It shows while a kept row's photo is not blurred, but for a photo on which the model found nothing.
  - Pressed, it works down the list one row at a time. It reads *Blurring 3 of 8…*, with *Stop* beside it.
  - A waiting row shows a spinner on its thumbnail, and each thumbnail turns blurred as its turn ends.
- **Every kept row does not block the screen.** The prices, the uses and the editor stay at hand, and *Keep N things* waits until the last row is done or *Stop* is pressed. A row unkept while it waits is skipped. A modal would hide the very rows that show the results, for about a second an item.

## Consequences

- **A person sees the item and less of its neighbours.** A neighbour inside the box stays sharp, and an item that matches its floor is not found. *Restore original* undoes each case.
- **The image grows by about 250 MB:** the weights and the graphs, 184 MB, and onnxruntime, 63 MB.
- **The memory that an instance needs rises to 1 GB at the default.** Railway's Hobby has room, and its Free Trial fits by a narrow margin. Render needs its 2 GB instance at $25 a month, or the setting `off` on the 512 MB one.
- **Whoever runs an instance sees the limit before installing.** The change updates, in the same commit:
  - `docs/install.md`: the memory that each host needs, Render's instance and the setting `off`
  - `docs/settings.md` and `.env.example`: the setting, its choices and their memory
  - `docs/running.md`: the worker's log lines and its memory
  - `docs/architecture.md`: the worker, the routes, the second photo file and the archive's version 3
  - `backend/knowledge/help/`: *Blur background* and *Restore original*, on the card and in the review
  - `CHANGELOG.md`, and the `AGENTS.md` files of the parts that change
- **No external service and no paid call.** The photos stay on the instance, and a run costs only the instance's CPU and memory.
- **The outline is only as good as the model's view.** An item lying sideways on its photo gets a weaker outline, since the model learnt on upright photos, and a stored item's photo, which has no box, may keep a neighbour sharp. *Restore original* undoes both.
