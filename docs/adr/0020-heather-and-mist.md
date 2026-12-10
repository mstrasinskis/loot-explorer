# ADR-0020: Heather and Mist is the app's style

**Status:** Accepted · 2026-10-12 · Updated 2026-12-10

## Context

- The app's look is shadcn/ui's "radix-luma" style over Tailwind CSS 4, in a fixed dark theme: `index.html` sets `class="dark"`, and the light values in the code are never seen.
  - The colours mix shadcn's tokens, whose dark values are Tailwind's slate, with Tailwind's palette classes, such as `text-slate-400` and `bg-amber-50`, and their `dark:` variants: palette classes in 22 components, `dark:` variants in 27, and five `theme-*` classes in `index.css` that hold more of them.
  - The type has twelve sizes, from 8 to 36 px, `text-sm` (14 px) the most common, in six weights from light to black, the headings in a serif and the section titles in small caps.
  - The radii run from 2 to 36 px, most of them computed from shadcn's `--radius` of 14 px, so that `rounded-2xl` is 25.2 px.
  - Heroicons and Lucide are both in use.
- The author designed a new look on a canvas of boards, every main screen on the phone and on the desktop, in a light and a dark theme: cool greys, one heather gradient, Onest for the headings, a ⋮ menu with the theme's choice, the contrasts fixed to WCAG AA. The renders of the boards are in [docs/style-guide/](../style-guide/).
- The author's constraints for the style: it must fit Tailwind's standard approach, because Tailwind stays the way the app is styled, so the font sizes are even, their line heights multiples of 4 px, and the radii are few; and no brand book for now.
- The alternatives:
  - **Keep the current look** and tidy it: the dark theme alone, the palette classes beside the tokens, the sizes and radii as they are.
  - **Tailwind's own palettes:** Tailwind 4.2 has a grey named `mist`, bluer than the canvas's greys, which were measured for contrast in both themes; the heather gradient has no counterpart there.
  - **A design token pipeline,** such as Style Dictionary or Figma variables: more machinery than one app with one author needs.
  - **Wrapping the shadcn primitives** in components of the app, with `src/components/ui/` kept as shadcn generates it: the parts that a primitive does not expose, such as a select's items or a dialog's overlay, would keep the old look.

## Decision

- **The style is Heather and Mist, Heath for short:** mist greys for every surface and text, a heather gradient for the one main action of a screen, a soft heather for what the app points out. [style-guide.md](../style-guide.md) is the reference; the renders show the screens, and where they differ from it, the guide wins.
- **Colour comes only from semantic tokens:** shadcn's variables, with a light value in `:root` and a dark one in `.dark`, and Heath's own, `heather`, `heather-soft`, `logo-mark`, `logo-name` and `overlay`. The two themes have the same steps, `popover` equal to `muted` and `accent` one step past it in both, so that nesting works the same in either. Components use the tokens' classes: no palette classes, no hex values and no `dark:` variants for colour.
- **Two themes, Auto by default.** The ⋮ menu offers Auto, Light and Dark, and Auto follows the system. The choice is the device's, a setting in `useUserStore`. A script file in the head applies it before the first paint, because the Content Security Policy admits no inline script, and `script-src 'self'` admits the file.
- **Type in even sizes, with line heights in multiples of 4 px:** Tailwind's `text-xs`, `text-sm`, `text-base`, `text-xl`, `text-2xl`, `text-4xl` and `text-6xl`, in two weights, 400 and 500, and in sentence case.
- **Four radii,** Tailwind's `rounded-lg`, `rounded-2xl`, `rounded-3xl` and `rounded-full`. shadcn's `--radius` and its computed steps go, so the classes mean Tailwind's defaults.
- **Tailwind's default spacing, shadows and breakpoints,** and no arbitrary values.
- **Onest for the headings and the figures, self-hosted** from `@fontsource/onest`, under the SIL Open Font License 1.1, and the system's UI font for the rest. The font files are part of the build, so no font service joins the third parties, and the policy stays as it is.
- **Lucide is the only icon set.**
- **WCAG 2.1 AA is the bar,** the level of EN 301 549. The guide lists the measured contrasts of the tokens, and a new pair is measured before it is used.
- **The shadcn primitives are restyled in place,** as shadcn intends when it copies them into `src/components/ui/`: their classes and variants change to the guide's, their structure and behaviour stay as generated, and `npx shadcn add` never runs again over a restyled file, because it would overwrite it.
- **No brand book.** The guide holds what the app needs of the logo: the mark, its colours, its smallest size and the favicon.
- **The guide's [checks](../style-guide.md#checks) keep the code to it:** searches over `frontend/src/` for the palette classes and `dark:`, the sizes and weights off the scale, the radii off the four, the arbitrary values and Heroicons, each of which prints nothing.

## Consequences

- **One npm dependency in, `@fontsource/onest`, and one out, `@heroicons/react`.** No new external service.
- **Every component changes,** the shadcn primitives in `src/components/ui/` among them, which `frontend/src/components/AGENTS.md` no longer forbids editing: it allows the guide's classes there, and the guide's checks cover `ui/` too.
- **The old look is gone:** no palette class, `dark:` variant or `theme-*` class is left, and the guide's checks keep them out.
- **Every screen is checked in both themes,** and so is every change to one.
- **The renders are a snapshot.** A screen or a state that the canvas lacks, such as the item's editor, is built from the guide's components alone, and the canvas then draws it ([backlog.md](../backlog.md#the-boards-that-the-canvas-lacks)).
- **The renders carry things the app does not have,** such as the figure of what was let go this year or the matrix of the decluttering. Each is a feature in the backlog, never part of a restyle.
- **The app's name is Loot Explorer,** with the tagline *Rethink your stuff.* The canvas still draws the wordmark of an earlier name, and its renders, made from copies of its boards, show *Loot Explorer* ([backlog.md](../backlog.md#the-boards-with-an-earlier-name)). The names that tokens or data depend on stay as they are: the tokens' prefix `loot_`, the database's file `loot-explorer.db`, the client header `X-Requested-With: loot-explorer`, the LangSmith project and the repository. Changing one of them is a task of its own, with its migration.
