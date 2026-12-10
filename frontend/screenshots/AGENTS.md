# AGENTS.md — frontend/screenshots

The README's pictures, which `npm run screenshots` takes. [frontend/AGENTS.md](../AGENTS.md) holds the frontend's commands and rules, and this file never repeats them.

## Pictures

- **README pictures:** `screenshots/` is not a test. `npm run screenshots` runs it with `playwright.screenshots.config.ts`, never with `npm run test:e2e`, and writes the README's ten pictures into `../docs/screenshots/`: five screens, each at a desktop's 1280 by 800 at a device scale of 1.5 and a phone's 390 by 844 at 2, in the light theme, with the clock, the locale and the time zone fixed, so that two runs write the same files. The two screens of photographs, the capture and *Your things*, are JPEG at quality 90, a third of a PNG's bytes, and the other three PNG. They are the real frontend over sample API responses written by hand, not a model's output.
  - `sample-data.ts` holds one sample account in the API's shapes: a catalog of 33 things, two of them marked, which the chat cites and the catalog page and Before you buy show, two conversations, one of them an answer with the groups of a search for replaceable things, a Before you buy session, and the capture's recognition, whose boxes sit on the things of a scene from `../demo-stuff/`.
  - `sample-api.ts` answers every `/api/` request from it through one `page.route`, and records any other request.
  - `screenshots.spec.ts` takes each screen once the page is still: no request open and none that the sample does not answer, the fonts loaded, every image decoded, nothing pending and no focus; otherwise it fails without the picture. The capture drives the real flow, the scene sent with `uploadPhoto()`, and the app crops the things itself.
  - `photos/` holds the committed photos of the sample, which `cut-photos.ts` cuts from the scenes in `../demo-stuff/` with Chromium's canvas, or copies from `../backend/seed/photos/`.
  - Nothing checks that the pictures are current: after a change of a screen that they show, run it again and look at them.
