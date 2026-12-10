# AGENTS.md — frontend/screenshots

The README's pictures, which `npm run screenshots` takes. [frontend/AGENTS.md](../AGENTS.md) holds the frontend's commands and rules, and this file never repeats them.

## Pictures

- **README pictures:** `screenshots/` is not a test. `npm run screenshots` runs it with `playwright.screenshots.config.ts`, never with `npm run test:e2e`, and writes ten pictures into `../docs/screenshots/`: five screens, each on a desktop and a phone. The theme, the clock, the locale and the time zone are fixed, so that two runs write the same files. The two screens of photographs are JPEG, to save bytes, and the others PNG. They show the real frontend over sample API responses written by hand, not a model's output.
  - `sample-data.ts`: one sample account in the API's shapes, which every screen shows.
  - `sample-api.ts`: answers every `/api/` request from the sample through one `page.route`, and records any other request.
  - `screenshots.spec.ts`: takes each screen once the page is still. It fails without the picture when a request is left unanswered, a font failed or something still loads. It waits for the pictures in the window alone, because a lazy one far below it never loads. The capture drives the real flow, with `uploadPhoto()`.
  - `photos/`: the sample's committed photos, which `cut-photos.ts` cuts from the scenes in `../demo-stuff/`, or copies from `../backend/seed/photos/`.
  - Nothing checks that the pictures are current. After a change to a screen that they show, run it again and look at them.
