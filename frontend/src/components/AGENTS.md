# AGENTS.md — frontend/src/components

The code map of `src/components/`, and the rules of its components. [frontend/AGENTS.md](../../AGENTS.md) holds the frontend's commands and rules, and this file never repeats them.

## Code map

- `app/`: the app shell.
  - `AppHeader`: the logo, the page's name, the shortcuts to *Your things* and *Before you buy*, and the ⋮ menu. The shortcut of the open page leaves the phone's header, so that the page's title keeps its room. The menu's items unmount when it closes, so the header itself holds `useClearConversation()`, whose confirmation must outlive the menu, and `useBeforeYouBuyCamera()`, whose alert outlives the click. `useHideOnScroll()` in `src/hooks/` hides it while the person scrolls down, and ignores the page's own scrolls.
  - `Composer`: the chat's message field, with the dictation of `src/features/dictation/`. While `busy` it holds the send and a new dictation, and keeps the text editable. A new `focusRequest` focuses the text with the caret at its end.
  - `AppDialog`, the dialogs of `useAppDialog()`, `LoadError`, a failed load with its retry, and the small parts: `ContentSection`, `BackLinkButton` and `Logo`.
- `fields/`: the reusable form fields. `OptionSlider` is built on Radix's slider, because shadcn's thumb takes no accessible name or value text. `TextListField`'s rows have stable keys, so a row keeps its input when the rows before it go.
- `ui/`: the shadcn primitives that the app renders. One that nothing renders is deleted, and `npx shadcn add` brings it back.

## Rules

- shadcn/ui is the base for UI primitives, restyled in place ([ADR-0020](../../../docs/adr/0020-heather-and-mist.md)). A file of `ui/` changes only in its classes and variants, to the guide's, and keeps shadcn's structure and behaviour. A primitive comes in with `npx shadcn add` and is restyled in the same change. Never run the command over a file that exists: it would overwrite the restyle.
- **Reusable field components** are controlled and value-based: `value` plus `onChange(value)`.
  - Their public props expose no DOM event or element types. Refs and events stay internal.
  - Parsing and formatting of typed inputs stay outside the fields. A number is typed as text into `TextField type="number"`, and `src/features/inventory/itemDraft.ts` or the settings turn it into the number.
  - `FieldBaseProps` in `fields/types.ts` holds what every field takes, and nothing that no caller passes. A prop that one field needs, such as the text field's `autoFocus`, is that field's own.
- A form field has an `id` or a `name`, which autofill and password managers recognize it by, and without which Chrome's Issues panel lists it. Radix's select and slider put a hidden native field in the form they sit in, named only by their `name`: `SelectField` therefore requires one, and `OptionSlider` names its field after `testIdPrefix`.
- Fields may receive `invalid` and `errorMessage` for presentation only. The editor decides what is valid, and `itemDraft.ts` turns its draft into values that the API accepts.
