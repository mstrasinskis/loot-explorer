# Heather and Mist

Heather and Mist, Heath for short, is the app's style: quiet mist greys for every surface and text, so that the photos of the belongings carry the colour, and one heather gradient for the action that matters on a screen. It has a light and a dark theme from the same tokens, and every rule maps onto Tailwind's default scales, so the code uses Tailwind's own classes and a few semantic colours, and nothing arbitrary. [ADR-0020](adr/0020-heather-and-mist.md) records the decision, and the [checks](#checks) keep the code to it.

The renders in [style-guide/](style-guide/) are the boards of the author's design canvas, a private claude.ai artifact (<https://claude.ai/artifact/LLzgMbYSdbevLkzbyUTb3R>), in both themes; [Screens](#screens) shows them. Where a render differs from a rule here, in a font size, a radius or a grey between two steps, the rule wins. The canvas still draws the wordmark in an earlier name, and the renders come from copies of its boards that write *Loot Explorer* ([backlog](backlog.md#the-boards-with-an-earlier-name)). The renders show a few things the app does not have yet, each with its entry in the backlog.

## Principles

- **Mist first.** Surfaces and text are greys. Colour comes from the photos of the belongings and from the one heather element.
- **One heather element per screen:** the screen's main action, such as *Keep 23 things*, or the composer's send button where nothing else is. Heather never marks a state, an error or a warning.
- **Chat first.** The assistant is the home page, and the composer is always at hand, at the foot of the screen.
- **Colour is never the only cue.** A selected segment is filled and announced, an error says what failed in words, an item's colour has its name.
- **Two themes, one set of tokens.** Every colour is a token with a light and a dark value, and no component writes a colour for one theme.
- **Tailwind's defaults.** Font sizes are even and their line heights multiples of 4 px, there are four radii, spacing follows the 4 px scale, and no class holds an arbitrary value.
- **Classes in the components.** A component styles itself with Tailwind's classes and the tokens'. `frontend/src/index.css` holds only the tokens, the two gradients, the base rules of the border, the focus and the page, and `.color-swatch`, the border that an item's colour swatch takes in each theme.

## Colour

### Tokens

Every colour is a CSS variable with a value for each theme, and a Tailwind class through `@theme inline`. The neutral tokens are shadcn's, so the primitives use them as they are; Heath adds the heather gradients, the logo's colours, the overlay and the photo's markers. The two themes have the same steps: `card`, `secondary` and `popover` equal `muted`, and `accent` is one step past `muted`, faint in the light theme, so that what nests in one theme nests in the other.

| Token | Class | Light | Dark | Use |
|-------|-------|-------|------|-----|
| `background` | `bg-background` | `#FCFCFD` | `#17171A` | The page, sheets, dialogs, and the fills that sit on a muted surface |
| `foreground` | `text-foreground` | `#212225` | `#E8E8EA` | Text, icons |
| `muted` | `bg-muted` | `#F0F1F5` | `#232327` | Panels, text fields, the composer, the segmented control's track, the person's chat bubble |
| `muted-foreground` | `text-muted-foreground` | `#686970` | `#97989E` | Secondary text: labels, meta, captions, placeholders |
| `card` | `bg-card` | `#F0F1F5` | `#232327` | Cards, the same grey as `muted` |
| `popover` | `bg-popover` | `#F0F1F5` | `#232327` | Menus, popovers, tooltips |
| `secondary` | `bg-secondary` | `#F0F1F5` | `#232327` | Round icon buttons on the page |
| `accent` | `bg-accent` | `#E9EAEF` | `#2B2C30` | Every hover: a menu item, a ghost button, a row that opens; the current page's menu item, the open menu button, the current row of a list on a muted surface |
| `primary` | `bg-primary` | `#707178` | `#9A9BA1` | Controls in a chosen state: the selected segment, a pressed answer, an on switch, the slider, the checkbox |
| `primary-foreground` | `text-primary-foreground` | `#FCFCFD` | `#17171A` | Text and icons on `primary` |
| `destructive` | `text-destructive` | `#A74149` | `#E59699` | Errors and the actions that delete |
| `destructive-foreground` | `text-destructive-foreground` | `#FCFCFD` | `#17171A` | Text on a filled `destructive` button |
| `border` | `border-border` | `#E7E8ED` | `#303034` | Hairlines between rows and sections, the foot bar's top, the slider's track |
| `input` | `border-input` | `#DEDFE7` | `#3B3B3F` | Outlined buttons, the sheet's grabber |
| `ring` | `outline-ring` | `#212225` | `#E8E8EA` | The focus outline |
| `heather-from` → `heather-to` | `bg-heather` | `#D6A0C4` → `#ADA0D8` | `#C491B3` → `#9D91C5` | The one main action of a screen |
| `heather-foreground` | `text-heather-foreground` | `#212225` | `#17171A` | Text and icons on `bg-heather` |
| `heather-soft-from` → `heather-soft-to` | `bg-heather-soft` | `#F6E7F1` → `#EEE9F8` | `#3D2E39` → `#35303F` | What the app highlights, such as the chip *+2 in October* |
| `heather-soft-foreground` | `text-heather-soft-foreground` | `#5E2F52` | `#EDC6E1` | Text on `bg-heather-soft` |
| `logo-mark` | `text-logo-mark`, `bg-logo-mark` | `#967F96` | `#AC93AD` | The logo's ring and dot |
| `logo-name` | `text-logo-name` | `#5A505C` | `#E1DBE2` | The app's name beside the mark |
| `overlay` | `bg-overlay` | `rgb(30 35 37 / 24%)` | `rgb(0 0 0 / 60%)` | The scrim under a sheet or a dialog |
| `marker` | `bg-marker`, `border-marker` | `#FCFCFD` | `#FCFCFD` | The markers on a photo, the same in both themes, since the photo under them stays the same |
| `marker-foreground` | `bg-marker-foreground`, `border-marker-foreground` | `#46474D` | `#46474D` | A marker's edge, and the dot of a thing that may be stored already |

`card-foreground`, `popover-foreground`, `secondary-foreground` and `accent-foreground` equal `foreground`. The gradients run at 120 degrees, from the first stop to the second.

This is the block in `frontend/src/index.css`, beside shadcn's mappings:

```css
:root {
  --background: #fcfcfd;
  --foreground: #212225;
  --card: #f0f1f5;
  --card-foreground: #212225;
  --popover: #f0f1f5;
  --popover-foreground: #212225;
  --primary: #707178;
  --primary-foreground: #fcfcfd;
  --secondary: #f0f1f5;
  --secondary-foreground: #212225;
  --muted: #f0f1f5;
  --muted-foreground: #686970;
  --accent: #e9eaef;
  --accent-foreground: #212225;
  --destructive: #a74149;
  --destructive-foreground: #fcfcfd;
  --border: #e7e8ed;
  --input: #dedfe7;
  --ring: #212225;
  --heather-from: #d6a0c4;
  --heather-to: #ada0d8;
  --heather-foreground: #212225;
  --heather-soft-from: #f6e7f1;
  --heather-soft-to: #eee9f8;
  --heather-soft-foreground: #5e2f52;
  --logo-mark: #967f96;
  --logo-name: #5a505c;
  --overlay: rgb(30 35 37 / 24%);
  /* The markers on a photo, the same in both themes, since the photo under them stays the same. */
  --marker: #fcfcfd;
  --marker-foreground: #46474d;
  color-scheme: light;
}

.dark {
  --background: #17171a;
  --foreground: #e8e8ea;
  --card: #232327;
  --card-foreground: #e8e8ea;
  --popover: #232327;
  --popover-foreground: #e8e8ea;
  --primary: #9a9ba1;
  --primary-foreground: #17171a;
  --secondary: #232327;
  --secondary-foreground: #e8e8ea;
  --muted: #232327;
  --muted-foreground: #97989e;
  --accent: #2b2c30;
  --accent-foreground: #e8e8ea;
  --destructive: #e59699;
  --destructive-foreground: #17171a;
  --border: #303034;
  --input: #3b3b3f;
  --ring: #e8e8ea;
  --heather-from: #c491b3;
  --heather-to: #9d91c5;
  --heather-foreground: #17171a;
  --heather-soft-from: #3d2e39;
  --heather-soft-to: #35303f;
  --heather-soft-foreground: #edc6e1;
  --logo-mark: #ac93ad;
  --logo-name: #e1dbe2;
  --overlay: rgb(0 0 0 / 60%);
  color-scheme: dark;
}

@theme inline {
  --color-destructive-foreground: var(--destructive-foreground);
  --color-heather-foreground: var(--heather-foreground);
  --color-heather-soft-foreground: var(--heather-soft-foreground);
  --color-logo-mark: var(--logo-mark);
  --color-logo-name: var(--logo-name);
  --color-overlay: var(--overlay);
  --color-marker: var(--marker);
  --color-marker-foreground: var(--marker-foreground);
  --font-heading: "Onest", ui-sans-serif, system-ui, sans-serif;
}

@utility bg-heather {
  background-image: linear-gradient(120deg, var(--heather-from), var(--heather-to));
}

@utility bg-heather-soft {
  background-image: linear-gradient(120deg, var(--heather-soft-from), var(--heather-soft-to));
}
```

### Rules

- **Only the tokens' classes.** No Tailwind palette classes, such as `text-slate-400`, `bg-amber-50` or `text-white`, no hex or `rgb()` values in a class, and no `dark:` variant for a colour: the `.dark` class switches the tokens.
- **Mist is the app's own grey,** a cool grey with a trace of violet, measured for contrast. Tailwind 4.2 has a palette named `mist` too, a bluer grey, and the app does not use it.
- **No opacity on text.** `text-foreground/70` and the like break the measured contrasts; secondary text is `text-muted-foreground`. Opacity is for the disabled state, `opacity-50`, and for the overlay, which holds its own.
- **The items' colours are data, not style.** The swatches of `src/item/itemColor.ts` keep their values in both themes, with their own border, so that a white or a black item stays visible on either background.
- **Heather is not a status.** A duplicate or a failure never turns heather. `bg-heather-soft` marks what the app points out, and a chip in it carries words.
- **A fill on a muted surface is `background`.** A text field, a secondary or an icon button, a neutral chip or a segmented control's track that sits on a card, a panel or a menu takes `bg-background` in place of `bg-muted` or `bg-secondary`, so that it stays a shape; the current row of a list there is `bg-accent`. Hover is `bg-accent` everywhere, on the page and on a muted surface alike.

## Contrast

The bar is WCAG 2.1 AA, the level that EN 301 549 sets for web content: 4.5:1 for text, 3:1 for large text and for the parts of a control that identify it. The pairs that the tokens make, measured:

| Pair | Light | Dark | Needs |
|------|-------|------|-------|
| `foreground` on `background` | 15.51 | 14.62 | 4.5 |
| `foreground` on `muted` | 14.09 | 12.80 | 4.5 |
| `foreground` on `accent` | 13.24 | 11.40 | 4.5 |
| `muted-foreground` on `background` | 5.33 | 6.22 | 4.5 |
| `muted-foreground` on `muted` | 4.84 | 5.44 | 4.5 |
| `muted-foreground` on `accent` | 4.55 | 4.85 | 4.5 |
| `primary-foreground` on `primary` | 4.74 | 6.45 | 4.5 |
| `destructive` on `background` | 5.86 | 7.80 | 4.5 |
| `destructive` on `muted` | 5.32 | 6.83 | 4.5 |
| `destructive-foreground` on `destructive` | 5.86 | 7.80 | 4.5 |
| `heather-foreground` on `heather-from` | 7.34 | 6.86 | 4.5 |
| `heather-foreground` on `heather-to` | 6.66 | 6.21 | 4.5 |
| `heather-soft-foreground` on its stops | 8.79 | 8.35 | 4.5 |
| `logo-name` on `background` | 7.48 | 13.15 | 4.5 |
| `primary` on `background`, a control | 4.74 | 6.45 | 3 |
| `primary` on `muted`, a control | 4.30 | 5.65 | 3 |
| `logo-mark` on `background`, a graphic | 3.55 | 6.42 | 3 |
| `marker-foreground` on `marker`, a graphic | 9.02 | 9.02 | 3 |

- **The heather button is told by its label.** Its fill stands at 2.11:1 against the light page, below 3:1, which WCAG accepts for a button that its text identifies, and above 6:1 against the dark page; its label stands above 6:1 on the fill.
- **A text field is a faint fill,** about 1.1:1 against the page, so it is never without its visible label, and its focus draws the outline.
- **A marker carries its own contrast,** white with a grey edge, so that one of the two stands out on any photo, light or dark.
- **The slider's track is a hairline,** `border` at 1.19:1 against the light page and 1.36:1 against the dark one. The thumb and the filled part, in `primary`, identify the control above 4:1, and the value is printed above it.
- **A new pair is measured before it is used,** and joins this table.

## Themes

- **Light, dark and Auto, which is the default.** Auto follows the system's `prefers-color-scheme`. The ⋮ menu offers the three as a segmented control.
- **The choice belongs to the device,** not to the account: it is a setting in `useUserStore`, beside the sign-in.
- **The `dark` class on `<html>` switches the tokens,** and `color-scheme` follows, so that the native controls and scrollbars match.
- **A script file in the head applies the choice before the first paint,** so the page never flashes the other theme. It is a file of its own, because the Content Security Policy admits no inline script. It reads the choice from the store's persisted JSON in `localStorage`, under the key `user-storage`, and a test guards that the key and the field match between `store.ts` and the script.
- **The `theme-color` meta follows the background:** there is one per scheme, and the script leaves only the theme's own in force, so that the browser's frame matches a choice that differs from the system's.

## Type

Two families: Onest, self-hosted, for the headings and the figures, and the system's UI font for everything else. Every size is an even number of pixels and every line height a multiple of 4 px: they are Tailwind's own classes.

| Role | Class | Size / line | Family and weight | For |
|------|-------|-------------|-------------------|-----|
| Display | `text-6xl` | 60 / 60 | Onest 400 | The one big number of a screen, such as *14* things let go |
| Figure | `text-4xl` | 36 / 40 | Onest 500 | A key amount, such as *$2.27* per use |
| Title | `text-2xl` | 24 / 32 | Onest 500 | Page and view titles, the item's name |
| Heading | `text-xl` | 20 / 28 | Onest 500 | Dialog titles, the figures of a statistics grid, the app's name |
| Card heading | `text-base` | 16 / 24 | Onest 500 | The heading inside a card or a panel |
| Body | `text-base` | 16 / 24 | System 400, 500 for a label that acts | Everything read or pressed: the chat, the buttons, the rows, the fields |
| Small | `text-sm` | 14 / 20 | System 400 or 500 | Section labels, labels above fields and figures, meta lines, captions, table headers, the credits, chips |
| Caption | `text-xs` | 12 / 16 | System 400 | The labels at the ends of a chart; the smallest size, and where Small fits, Small |

- **Only these seven classes.** `text-lg` (18) and `text-3xl` (30) have no role, nor do `text-5xl` and above. No arbitrary sizes, such as `text-[13px]`.
- **A section's label,** such as *Account* in Settings, is Small in `text-muted-foreground`, `font-normal`, with `mt-8` above it, and stays a heading element, `<h2>`. A page's title and a group's name are Titles.
- **Two weights,** `font-normal` and `font-medium`. No light, semibold, bold or black.
- **Sentence case everywhere,** in titles and buttons too. No `uppercase`, no small caps, no letter spacing.
- **Figures** that line up, in a table or a grid, are `tabular-nums`. A figure's unit follows it in Small or Body in `text-muted-foreground`: *14* things, *$2.27* per use.
- **Lines of reading text** stay under about 70 characters, `max-w-prose` or the chat column.
- **Onest** comes from `@fontsource/onest`, weights 400 and 500, bundled with the app. `font-heading` is Onest with the system font as its fallback; `font-sans` stays the system font.

## Radius

Four radii, Tailwind's own. shadcn's `--radius` and the steps computed from it go, so the classes mean Tailwind's defaults.

| Class | Radius | For |
|-------|--------|-----|
| `rounded-lg` | 8 px | Small things: thumbnails up to 48 px, menu items, tooltips, the checkbox |
| `rounded-2xl` | 16 px | Cards and panels, menus and popovers, text fields, the photos in the chat, thumbnails of 64 px |
| `rounded-3xl` | 24 px | Sheets (`rounded-t-3xl`), dialogs, large photos, the person's chat bubble |
| `rounded-full` | — | Buttons, chips, the composer, segmented controls, switches, the slider's thumb, avatars, dots |

- **Not used:** `rounded`, `rounded-xs`, `rounded-sm`, `rounded-md`, `rounded-xl`, `rounded-4xl` and arbitrary radii.
- **Nested corners are concentric:** an element close inside another has the outer radius less the gap. A menu at `rounded-2xl` with `p-2` holds its items at `rounded-lg`, and the composer at `rounded-full` holds round buttons.

## Spacing and layout

- **Tailwind's spacing scale,** whose unit is 4 px: `gap-2`, `p-4`, `mt-6`. Half steps, such as `p-1.5`, only inside controls.
- **No arbitrary values,** such as `h-[42px]`, `w-[264px]` or `tracking-[0.2em]`. Arbitrary variants, which shadcn's primitives use to reach their children, are fine.
- **Mobile first.** The base classes are the phone's layout, and `lg:` (1024 px) switches to the desktop's.
- **The phone:** the page's gutter is `px-6`, the header `h-16`, and the composer sits at the foot of the screen, clear of the home indicator.
- **The desktop:** the header has `px-8`; the chat is a column of `max-w-3xl` in the middle; the item opens as a panel beside it, not over it.
- **Touch targets are at least 44 px,** `h-11` or `size-11`, also where the visible control is smaller: a switch or a slider gets its height from its row or its padding.

## Elevation

- **Surfaces are flat.** Cards and panels are fills, `bg-card` or `bg-muted`, with no shadow and no border.
- **Only floating layers have a shadow:** menus, popovers, sheets and dialogs take `shadow-xl`, over `bg-overlay` where they are modal.
- **Hairlines,** `border-border`, separate the rows of a list and the sections of a page.

## Icons

- **Lucide only,** from `lucide-react`.
- **Sizes:** `size-4` beside Small text, `size-5` in buttons, rows and menus, `size-6` alone in the header. The stroke is Lucide's default.
- **An icon-only button has an `aria-label`,** and its icon is `aria-hidden`.
- **The common ones:**

  | Where | Icon |
  |-------|------|
  | The header's menu | `EllipsisVertical` |
  | The header's shortcuts, *Your things* and *Before you buy* | `Backpack`, `ShoppingCart` |
  | *Clear chat* and *Settings* in the menu | `Eraser`, `SlidersVertical` |
  | The current page in the menu | `Check` |
  | The composer: a photo, dictate, stop recording, send | `Camera`, `Mic`, `Square` filled, `ArrowUp` |
  | Back, the item's paging, a row that opens something | `ChevronLeft`, `ChevronLeft` and `ChevronRight`, `ChevronRight` |
  | Close | `X` |
  | Edit, delete | `Pencil`, `Trash2` |
  | Add a note | `Plus` |
  | The marks, *Loved* and *Rethink* | `Heart`, filled while *Loved* is pressed, and `CircleHelp` |
  | The weather line | the icon of the weather code, such as `CloudRain` |

## Focus and motion

- **One focus style for everything:** a base rule draws `outline-2 outline-offset-2 outline-ring` on `:focus-visible`. Components draw no focus rings of their own, so shadcn's `focus-visible:ring-3` goes.
- **Transitions are short:** 150 to 200 ms, `duration-150` or `duration-200`, on colour, opacity and transforms. Sheets and dialogs slide or fade in with `tw-animate-css`.
- **Movement waits for `motion-safe:`,** such as a sheet's slide or a menu's zoom, so that reduced motion keeps only the fades.

## Components

### Buttons

Buttons are pills: `rounded-full text-base font-medium`, with a `size-5` icon before the label where one helps.

- **Sizes:** `h-11 px-5` by default; `h-12 px-6` for the main action at the foot of a phone screen; `h-9 px-4` for a compact button on the desktop; `size-11` for an icon button.
- **By role:**
  - **Heather:** `bg-heather text-heather-foreground`, the one main action of a screen: *Keep 23 things*, *Sign in with a passkey*, *I don't need it*.
  - **Primary:** `bg-primary text-primary-foreground`, a chosen state, such as the pressed answer of *Same one, skip it* or *Keep both*, and the main action where heather is taken on the screen, such as the composer's send button.
  - **Outline:** `border border-input bg-background`, a secondary action on the page: *Sign out*.
  - **On a muted surface:** `bg-background` with no border, the secondary action inside a card, a panel or a menu, and the composer's camera and microphone buttons.
  - **Ghost:** no fill, `hover:bg-accent`, the quiet action: *Cancel*, *Bring it back*.
  - **Icon:** `size-11`, ghost or `bg-secondary`, which is `bg-background` on a muted surface.
  - **Destructive:** the action that leads to a deletion is outlined with `text-destructive`, such as *Delete catalog*; the confirmation's own button is filled, `bg-destructive text-destructive-foreground`.
  - **Link:** inline text with `underline underline-offset-4`, such as the credit to Open-Meteo.
- **In code** the roles are the variants of `Button`: `heather`, `default` for primary, `outline`, `on-muted`, `ghost`, `secondary` for the filled icon button, `destructive`, `destructive-filled` for the confirmation, and `link`. Its sizes are `default`, `lg`, `sm`, which is compact from `lg:` only, so that a phone keeps its 44 px targets, and `icon`.
- **States:** filled buttons take `hover:brightness-95`, the others `hover:bg-accent`; a disabled button is `opacity-50` and takes no pointer events; a pending one keeps its size and says what it does, such as *Saving…*.

### The composer

`rounded-full bg-muted p-1.5`, at the foot of the chat: the camera button, `size-11 rounded-full bg-background`, the text in Body with its placeholder in `text-muted-foreground`, and the send button, `size-11 rounded-full bg-heather`. On the desktop the camera button is a pill with its label, *Add from a photo*. Where a screen has a heather button of its own, such as an open item, the send button is `bg-primary`. The text is a textarea that grows with its content, `field-sizing-content`, to `max-h-40`, then scrolls; with one line the composer is `rounded-full`, from the second `rounded-3xl`, and its buttons stay at its foot, `items-end`.

The microphone, `size-11 rounded-full bg-background`, stands between the text and the send button, and turns into *Stop recording*, `bg-primary` with a filled `Square`, while it records. Above the pill, a line in Small, `text-muted-foreground`, says *Recording · 0:12 of 2:00* after a pulsing `Mic`, or *Transcribing…*, pulsing, with *Cancel* at its right, a ghost button in `sm`; a failed dictation's text stands there instead, in `text-destructive`, until the next dictation or keystroke. The renders predate the microphone.

### The foot bar

On the phone, a screen with a main action and a way out, such as the capture review, ends in a bar: `sticky bottom-0 border-t border-border bg-background px-6 pt-3 pb-4`, clear of the home indicator as the composer is, with *Cancel* as a ghost button at its left and the main action, `h-12` and heather, filling the rest. The list above it ends with `pb-4`, so that its last row clears the bar. On the desktop the bar sticks at the foot of the list's column, with `lg:pt-4 lg:pb-6` and its buttons at the right, so that the main action stays in view however long the list; where nothing scrolls, such as the screen before a photo, it closes the content without its hairline.

### The header

`h-16`, the logo at its left, with its tagline on the home page, which has no name of its own, and at its right the shortcuts to *Your things* and *Before you buy*, then the ⋮ button. A shortcut is a ghost button: on the phone round, `size-11`, with its icon alone at `size-6` and its label `sr-only`, and on the desktop a pill with its icon at `size-5` and its label. While its page, or a page under it, is open, it is `bg-accent` with `aria-current="page"` on the desktop, and on the phone it leaves, so that the page's title keeps its room. The wordmark keeps to one line, and the tagline shows whole or not at all: where the header is too narrow for it, as on a phone 375 px wide, it leaves, and nothing cuts it. The start screen keeps only the logo with its tagline, and its content stands in a column of `max-w-md` in the middle. On the desktop the page's name follows the logo after a slash, in Body, `text-muted-foreground`. An inner page, such as Settings, shows a back button at the header's left, before the logo on the desktop, and on the phone with its title in the logo's place; a flow with a *Cancel* of its own, the capture review, keeps the logo, loses the shortcuts and the menu and shows its name at the right in the menu's place, in Body, `text-muted-foreground`. The header sticks to the top, `sticky top-0 bg-background`: once the page has scrolled past it, scrolling down slides it away, `-translate-y-full` over `duration-200`, and the first scroll up brings it back, as does the keyboard's focus. The page's own scrolls, such as a chat's to its latest turn, leave it where it is, and with reduced motion it fades instead of sliding.

### Fields

- **A text field:** `h-12 rounded-2xl bg-muted px-4 text-base`, with no border. Its label is above it in Small, `font-medium`, and its help text below it in Small, `text-muted-foreground`. An invalid field says why in its help text in `text-destructive`, with `aria-invalid`.
- **A textarea:** the same, with `py-3` and its height from its rows.
- **A select:** a text field with a `ChevronDown`; its list is a menu.
- **A switch:** a track of `h-5 w-9`, `rounded-full`. On: the track `bg-primary`, the knob `bg-primary-foreground`. Off: the track outlined in `primary`, the knob `bg-primary`.
- **A slider:** a track of `h-1 rounded-full bg-border`, filled with `bg-primary` up to the thumb, a thumb of `size-3.5 rounded-full bg-primary`; the label and the value above it in Small, the label in `text-muted-foreground`, the value in `text-foreground font-medium`.
- **A segmented control:** `inline-flex rounded-full bg-muted p-1`; segments of `h-9 rounded-full px-3 font-medium`, in Body, or in Small inside a menu; the selected one `bg-primary text-primary-foreground`, with `aria-pressed` or the radio role. On a muted surface, the menu among them, the track is `bg-background`.
- **A checkbox:** `size-6 rounded-lg border-2 border-primary`; checked, `bg-primary` with a `Check` in `text-primary-foreground`. Its label makes the 44 px target.

### Chips

`h-7 rounded-full px-3 text-sm font-medium`, in three kinds: neutral, `bg-muted text-foreground`, `bg-background` on a muted surface; highlighted, `bg-heather-soft text-heather-soft-foreground`, for what the app points out; and outlined, `border border-input`, for a guess, such as an inferred purpose, with a question mark after its word. In code they are the variants of `Badge`: `default`, `on-muted`, `highlighted` and `outline`.

### Cards and panels

`rounded-2xl bg-card p-4`, with no border and no shadow. A card's heading is a Card heading; a panel inside a page, such as *Needs a look* on the capture review, is the same.

### Lists and tables

- **A list's rows** are separated by hairlines, `divide-y divide-border`, and are at least `h-11`. A row that opens something ends with a `ChevronRight` in `text-muted-foreground`.
- **The current row,** where a list drives a panel beside it, such as the things of the capture review: `bg-muted`, a bar of `w-1 rounded-full bg-primary` at its left edge, and `aria-current="true"`; on a muted surface, `bg-accent`. A row that opens something takes `hover:bg-accent`.
- **A table's header** is Small in `text-muted-foreground`, `font-normal`; its figures are `tabular-nums`, aligned right.

### The menu

The ⋮ button in the header, `size-11`, `bg-accent` while the menu is open. The menu is `w-72 rounded-2xl border border-border bg-popover p-2 shadow-xl`. Its items are `h-11 rounded-lg px-3` in Body, with a `size-5` icon; a hovered or focused item is `bg-accent`, and the current page's item is `bg-accent` with a `Check`. The Theme row holds the segmented control, with its track in `bg-background`: its segments are the menu's radio items, in Small, which the arrow keys reach like the other items, and a choice keeps the menu open, so that the theme changes in sight.

### Sheets, panels and dialogs

- **On the phone, the item opens as a bottom sheet:** `rounded-t-3xl bg-background shadow-xl` over `bg-overlay`, with a grabber of `h-1 w-9 rounded-full bg-input` at its top.
- **On the desktop, the item opens as a panel beside the chat,** separated by a hairline.
- **A dialog,** such as an editor or a confirmation: `max-w-md rounded-3xl bg-background p-6 shadow-xl` over `bg-overlay`, with its title as a Heading and its actions at its foot, the main one last.

### Photos

`object-cover`, never stretched, but on the item's card, which shows its photo whole: a square, `aspect-square object-contain` on `bg-muted`, in the left of two columns, `grid grid-cols-2 items-start gap-4`, with the name, the category and the colours in the right, so that a photo of another shape keeps muted bars beside it. Large photos, the item's and the capture's, are `rounded-3xl`; the photos in the chat are `rounded-2xl`, with the name under them in Small; thumbnails are `size-12 rounded-lg` in a row of one line and `size-16 rounded-2xl` in a row of two, such as the capture's rows with their sliders. The catalog page's tiles are square and `rounded-2xl`, three to a row on the phone and up to eight as the page widens, with the name under them in Small on the phone, on up to two lines, and on the desktop over the photo's foot, `rounded-lg bg-background`, while the pointer or the focus is on the tile; a tile without a photo is `bg-muted` with its category's icon and its name in `text-muted-foreground`. A marked thing carries its mark's icon at `size-4` in a `size-7 rounded-full bg-background` disc at the photo's top right.

Where the instance offers the background blur, a photo carries its control. On the item's card it is a round button of the `Focus` icon alone, `size-11 bg-background`, at the photo's bottom right, named *Blur background* or *Restore original*, primary once the photo is blurred, with a spinner in place of its icon while it works; in the photo's editor, a pill with the icon and its label beside the rotations. On a kept row of the capture review it is a `size-6 rounded-full` button with a `border-2 border-background` ring at the photo's top right, neutral, and primary once the background is blurred, when its label turns from *Blur background* to *Restore original*, its target widened to 44 px around it; while the row waits its turn, a spinner turns in a `size-7 rounded-full bg-background` disc over the photo.

### The chat

- **The person's message:** a bubble on the right, `rounded-3xl bg-muted px-4 py-2`, in Body.
- **The assistant's answer:** plain Body text on the page, with no bubble; the cited items as a row of photos with their names; a footer line in Small, `text-muted-foreground`: the credit to Open-Meteo, the tool calls and the answer's price.
- **The saved things:** after the capture review, the chat opens with a line in Body, *Added 3 things to your catalog.*, and the saved things as a row of photos with their names, as an answer's items.
- **What a request cost:** the answer's price, and as it, under a session's turn and under a recognized photo, a line at the right in Small, `text-muted-foreground`, and at the end of the analysis's line after a dot. A checkbox in Settings hides them all; it is on by default.
- **The groups of a search:** under the answer, a card per group, `rounded-2xl bg-card p-4`, headed by the job that its things share in `font-medium`, and a row per thing: its photo at `size-16 rounded-2xl`, its name as a link, *Could go* and *Only this one:* in Small, `text-muted-foreground`, and the two mark buttons, small, a fill of `bg-background` on the card, the pressed one primary, with `aria-pressed`. A line in Small, `text-muted-foreground`, under the groups counts the pairs compared. The item's card holds the same two buttons under its name, outlined there until pressed.
- **The open item:** while its panel is open beside the chat, its photo in the chat has an outline, `outline-2 outline-offset-2 outline-primary`, and its link `aria-current="true"`.
- **Thinking:** a line in `text-muted-foreground` with a pulse, in the answer's place. Above it, the steps: a line for each tool call as it ends, in words, such as *Searched your things for “boots”: 1 item*, until the answer takes their place; the answer's list of tool calls keeps the calls as they were made. The composer stays as it is, its text editable and its send held. While a search for replaceable things runs, its progress, the pairs compared and the time left, takes the thinking line's place.

### The logo

The mark is a thin ring open at its top right, with round ends, and a dot inside, in `logo-mark`; the canvas draws it in CSS, and the app as an inline SVG in `currentColor`, `size-6 text-logo-mark`, which needs no CSS of its own. The name beside it is the wordmark *Loot Explorer*, written as in a sentence, in `logo-name`, Heading, `font-heading`. The tagline, *Rethink your stuff.*, belongs to the logo and never stands in a sentence. Up to 40 px the ring keeps a stroke of at least 1.5 px, so that the favicon still reads as a ring. [logo.png](style-guide/logo.png) shows it at its sizes. The favicon and the manifest's icon are `public/favicon.svg`, the same mark drawn for 16 px, in the colour of each scheme.

### Figures and charts

- **The figure** of a screen is a Display or a Figure with its unit after it, and its label above in Small.
- **A statistics grid,** such as the item's figures or the AI use in Settings: two or three columns, each value a Heading in `font-heading`, each label under or above it in Small.
- **A chart** is a line in `primary`, about 1.5 px, with a dot at the latest point and a dashed line for what is projected; the labels at its ends only, in Caption; no grid, no legend. Under the line, where the chart is what the app points out, such as the catalog's size on the home, a fill in `heather-soft` fading to transparent towards the bottom; a chart inside a card has no fill.

### Loading, empty and failed

- **Loading:** a `bg-muted` shape with `animate-pulse` where the content will be, or the thinking line.
- **Empty:** one sentence of what will be here, and one action where it helps.
- **Failed:** text, not a red box: a sentence in `text-destructive` beside what failed, and a *Try again* button where a retry helps. The app's texts for the error codes stay as they are ([frontend/AGENTS.md](../frontend/AGENTS.md#api-rules)).

## Words

- **Sentence case,** in titles and buttons too.
- **A button says what happens:** *Keep 23 things*, *Let it go*, *Ask about it*.
- **The belongings are things** in what the person reads: *14 things*, *I found 24 things*. *Item* stays the code's word.
- **The assistant speaks as I,** and the app calls the person you.
- **Numbers as figures,** with the unit after: *3 y 2 m*, *every 2 weeks*, *$15/yr*.
- **Money** is in US dollars, the app's only currency, with its sign, and cents only when it has them: *$24*, *$0.92*.
- **No exclamation marks and no emoji.** An error says what failed and what to do, and never blames the person.

## Accessibility

- **WCAG 2.1 AA:** the contrasts above, every control reachable by keyboard in the reading order and showing the focus outline, and the targets of 44 px.
- **Every field has its visible label,** and every icon-only button its `aria-label`.
- **States are announced:** `aria-pressed`, `aria-checked`, `aria-current` on the current page's menu item, on the current row of a list and on the open item's photo in the chat, `aria-invalid`.
- **Photos have an `alt`,** the item's name; decorative icons are `aria-hidden`.
- **Text scales:** the sizes are in rem, and the page works at 200% zoom.
- **Motion respects `prefers-reduced-motion`.**

## Checks

These searches, run in `frontend/` over the whole of `src/`, the `.ts` files with class strings and `index.css` among them, list the classes that break a rule: the palette colours and `dark:`; the font sizes, weights and letter spacing; the radii; and the arbitrary values and Heroicons. Each must print nothing. They cover `src/components/ui/` too, whose primitives are restyled in place. The radius search skips the lines of comments, where *rounded* is a plain word. They use `git grep -P` for its word boundaries, which Apple's git and the usual Linux builds support; it searches the files that git tracks, and `--untracked` adds the new ones.

```bash
git grep -nP '\b(bg|text|border|ring|outline|fill|stroke|from|via|to|divide|placeholder|decoration|shadow|accent|caret)-(slate|gray|zinc|neutral|stone|mist|mauve|olive|taupe|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose|black|white)\b|\bdark:|\[#[0-9a-fA-F]{3,8}\]|\[(rgb|rgba|hsl|oklch)\(' -- src
```

```bash
git grep -nP '\btext-(lg|3xl|5xl|7xl|8xl|9xl)\b|\btext-\[|\bfont-(thin|extralight|light|semibold|bold|extrabold|black)\b|\b(uppercase|small-caps)\b|\btracking-' -- src
```

```bash
git grep -nP '^(?!\s*(//|/?\*|\{/\*)).*\brounded(-(t|r|b|l|s|e|tl|tr|br|bl|ss|se|es|ee))?(-(xs|sm|md|xl|4xl|\[[^\]]*\]))?(?![\w-])' -- src
```

```bash
git grep -nP -e '-\[[0-9.]+(px|rem|em|%|vh|vw|dvh|svh|lvh|ch)\]|\[calc\(|@heroicons' -- src
```

## Screens

The renders, light on the left and dark on the right. The phone boards are 390 points wide, rendered at twice that, and the desktop boards 1440 by 900. A click opens one at full size.

### Home

| Light | Dark |
|-------|------|
| <a href="style-guide/home-phone-light.png"><img src="style-guide/home-phone-light.png" width="240" alt="Home on the phone, light"></a> | <a href="style-guide/home-phone-dark.png"><img src="style-guide/home-phone-dark.png" width="240" alt="Home on the phone, dark"></a> |
| <a href="style-guide/home-desktop-light.png"><img src="style-guide/home-desktop-light.png" width="400" alt="Home on the desktop, light"></a> | <a href="style-guide/home-desktop-dark.png"><img src="style-guide/home-desktop-dark.png" width="400" alt="Home on the desktop, dark"></a> |

The chat with an answer and its items, the composer with the camera, and above the chat a trial whose last day has come, which the app does not show, since it has no trials ([ADR-0036](adr/0036-decluttering-in-the-chat.md)). Not in the app yet: the figure and the chart of what was let go this year ([backlog](backlog.md#what-you-let-go-this-year)), and photos dropped on the composer ([backlog](backlog.md#photos-dropped-on-the-composer)).

### The menu

| Light | Dark |
|-------|------|
| <a href="style-guide/menu-phone-light.png"><img src="style-guide/menu-phone-light.png" width="240" alt="The menu on the phone, light"></a> | <a href="style-guide/menu-phone-dark.png"><img src="style-guide/menu-phone-dark.png" width="240" alt="The menu on the phone, dark"></a> |
| <a href="style-guide/menu-desktop-light.png"><img src="style-guide/menu-desktop-light.png" width="400" alt="The menu on the desktop, light"></a> | <a href="style-guide/menu-desktop-dark.png"><img src="style-guide/menu-desktop-dark.png" width="400" alt="The menu on the desktop, dark"></a> |

Declutter, Theme and Settings; the app's menu holds *Your things*, *Before you buy*, *Clear chat*, Theme and *Settings*. The dark renders show the segmented control's track blending into the menu; the guide gives it `bg-background` there, in both themes.

### Capture

| Light | Dark |
|-------|------|
| <a href="style-guide/capture-phone-light.png"><img src="style-guide/capture-phone-light.png" width="240" alt="The capture review on the phone, light"></a> | <a href="style-guide/capture-phone-dark.png"><img src="style-guide/capture-phone-dark.png" width="240" alt="The capture review on the phone, dark"></a> |
| <a href="style-guide/capture-desktop-light.png"><img src="style-guide/capture-desktop-light.png" width="400" alt="The capture review on the desktop, light"></a> | <a href="style-guide/capture-desktop-dark.png"><img src="style-guide/capture-desktop-dark.png" width="400" alt="The capture review on the desktop, dark"></a> |

The review of a photo: the markers on the photo, *Needs a look* for a possible duplicate, a row per thing with its price, use and time owned as sliders and its keep switch, and the main action. The app keeps a row for every thing, the one that needs a look among them, whose switch shows the panel's answer, so that the rows stay in place when the check answers; the list therefore has no heading of its own and shows every row. A skipped thing keeps its sliders, disabled. The price steps from $0 to $1,000, finer where most things cost, and a price that recognition gave between two steps, or above the last, shows as it is until its slider moves; the use takes short labels, such as *1–2× a year*, and the time owned starts at *Brand New*, under the other two on a phone. A row keeps the editor's button beside its switch, for the name, the notes and the other fields. The desktop's table, with the columns *Item*, *Price*, *Use*, *Owned* and *Keep*, starts at `2xl`: below it the list's half of the screen leaves the name too little room beside the three sliders, so up to `2xl` the rows are the phone's. Where the instance offers the background blur, a line above the rows holds at its right *Blur backgrounds*, an outline button, and while a run goes *Blurring 3 of 8…* in Small, `text-muted-foreground`, beside *Stop*; the rest of the review stays at hand meanwhile, and only the main action waits for the run. Not in the app yet: a row pointing at its marker ([backlog](backlog.md#a-capture-row-pointing-at-its-marker)), and a missed thing added by a click on the photo ([backlog](backlog.md#a-missed-thing-from-a-point-on-the-photo)).

### The end of a trial

| Light | Dark |
|-------|------|
| <a href="style-guide/trial-done-phone-light.png"><img src="style-guide/trial-done-phone-light.png" width="240" alt="The end of a trial on the phone, light"></a> | <a href="style-guide/trial-done-phone-dark.png"><img src="style-guide/trial-done-phone-dark.png" width="240" alt="The end of a trial on the phone, dark"></a> |

The render shows the end of a trial, full screen on the phone, a screen that the app does not have: a thing that the person doubts is marked *Rethink*, and leaves the catalog by the bin of its card ([ADR-0036](adr/0036-decluttering-in-the-chat.md)). The boards of the marks are not drawn yet ([backlog](backlog.md#the-boards-that-the-canvas-lacks)).

### The item

| Light | Dark |
|-------|------|
| <a href="style-guide/item-phone-light.png"><img src="style-guide/item-phone-light.png" width="240" alt="The item on the phone, light"></a> | <a href="style-guide/item-phone-dark.png"><img src="style-guide/item-phone-dark.png" width="240" alt="The item on the phone, dark"></a> |
| <a href="style-guide/item-desktop-light.png"><img src="style-guide/item-desktop-light.png" width="400" alt="The item on the desktop, light"></a> | <a href="style-guide/item-desktop-dark.png"><img src="style-guide/item-desktop-dark.png" width="400" alt="The item on the desktop, dark"></a> |

A sheet on the phone, a panel beside the chat on the desktop: the square photo with the name beside it, the marks, the cost per use and the figures, the functions as neutral chips, the notes, and the actions. The renders predate the functions and the square photo. The chat stays at hand beside the panel, and a photo in it opens its item in the panel. The line under the name says *in the* before the container, which fits a box or a bag, because the app does not know whether a container is a shelf. Until the chart's figures exist, the grid holds two columns: *Paid*, *Upkeep* when the item has one, *Owned*, and *Worn* or *Used*. *Edit* is an icon on the phone and a pill with its label on the desktop, and *Delete* an icon beside it. Not in the app yet: the chart of the cost per use over the years, with *Spent so far* and *Uses so far* ([backlog](backlog.md#cost-per-use-over-the-years)). *Ask about it* starts the chat's message with the item's name in place of the render's placeholder, *Ask about the yellow rain jacket…*.

### Decluttering

| Light | Dark |
|-------|------|
| <a href="style-guide/decluttering-phone-light.png"><img src="style-guide/decluttering-phone-light.png" width="240" alt="Decluttering on the phone, light"></a> | <a href="style-guide/decluttering-phone-dark.png"><img src="style-guide/decluttering-phone-dark.png" width="240" alt="Decluttering on the phone, dark"></a> |
| <a href="style-guide/decluttering-desktop-light.png"><img src="style-guide/decluttering-desktop-light.png" width="400" alt="Decluttering on the desktop, light"></a> | <a href="style-guide/decluttering-desktop-dark.png"><img src="style-guide/decluttering-desktop-dark.png" width="400" alt="Decluttering on the desktop, dark"></a> |

The renders show a decluttering page, with the start, the trials and the sessions in a column beside the item and a session, which the app does not have: decluttering is a search in the chat ([ADR-0036](adr/0036-decluttering-in-the-chat.md)). The app shows the groups of a search under the chat's answer, each headed by the job that its things share, every thing with its photo and its name, *Could go* when another thing of the group does its job, *Only this one:* with what only it does, and the buttons *Loved* and *Rethink*, which the item's card has too; *Your things* filters by the marks with the chips *Loved* and *To rethink*, and shows a thing's mark in its photo's corner. Not drawn yet: the groups in the chat, the mark buttons and the chips of the marks ([backlog](backlog.md#the-boards-that-the-canvas-lacks)). Not in the app yet: the matrix, of a group's things against their purposes ([backlog](backlog.md#the-decluttering-matrix)).

### Settings

| Light | Dark |
|-------|------|
| <a href="style-guide/settings-phone-light.png"><img src="style-guide/settings-phone-light.png" width="240" alt="Settings on the phone, light"></a> | <a href="style-guide/settings-phone-dark.png"><img src="style-guide/settings-phone-dark.png" width="240" alt="Settings on the phone, dark"></a> |
| <a href="style-guide/settings-desktop-light.png"><img src="style-guide/settings-desktop-light.png" width="400" alt="Settings on the desktop, light"></a> | <a href="style-guide/settings-desktop-dark.png"><img src="style-guide/settings-desktop-dark.png" width="400" alt="Settings on the desktop, dark"></a> |

The account with its name, the sign-outs and *Delete catalog*, the passkeys, each marked *Syncs* or *Stays on one device*, with *Add a passkey* and *Add a device*, the notes about the person, the AI use, which ends with the checkbox that shows what each request cost, and the functions: *Refresh functions*, a secondary button, with the run's progress and then its result under it in Small. The renders show an account token and a Currency section with an exchange rate, which the app does not have: an account has a name and passkeys, and no password, and the prices are in US dollars. They predate the Passkeys and Functions sections. The notes keep a *Save* button, which the renders leave out, because the list is saved as a whole; it waits until the list changes.

### The logo

<a href="style-guide/logo.png"><img src="style-guide/logo.png" width="620" alt="The logo: the mark, the name and the tagline, at their sizes and in their colours"></a>

The board of the mark, with the wordmark and its tagline, *Rethink your stuff.* It lists 500 to 600 for the interface's accents; the guide keeps 500.
