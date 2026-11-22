# ADR-0016: Notes replace the descriptive fields of an item

**Status:** Accepted · 2026-10-11 · Updated 2026-11-22

## Context

- An item had a description of up to 2,000 characters, up to 50 tags, a material from a closed list, a weight and dimensions in centimeters, all guessed by the recognition and editable in the form. The description was the one field with facts in it. Nothing read the tags, the weight and the dimensions but the item dialog, and the material was one word that the description usually said too.
- Decluttering ([product-direction.md](../product-direction.md), [excess-review-proposal.md](../excess-review-proposal.md)) needs more of what an item is for and what the person said about it: purposes, habits, reasons to keep, links between items such as "the pump for this bike", and facts about the person. Each statement needs to say where it came from, the recognition, the person or the decluttering agent, and when, so that a later session can tell an inference from what the person stated.
- A model is the main reader of this text: the embedding that the catalog search and the duplicate check rank by, and the assistant's tools. A model reads a sentence as well as a field, and better than a tag.
- The alternatives: typed notes, with a kind per note such as purpose or feature, which needs a list of kinds that the next feature extends; a table of links with a relation type, the same; a field per kind of fact, which the form grows with; or free-text notes whose kind is in their text.

## Decision

- **Notes replace the description, the tags and the material.** A note is one statement in free text of up to 500 characters, with a source, `recognition`, `user` or `decluttering`, and the time of its first save. Its kind lives in its text: what the item is, what it is made of, a feature, a purpose, what the person said. An item has at most 30.
- **The weight and the dimensions go.** Nothing computed with them, and the space an item takes is a note when it matters. They are cheap to bring back.
- **One table, `notes`, holds the notes about items, the links between items and the facts about the person.** A note with an item is about it. A note without one is about the person, and the profile API writes those. A note with a related item is a link to that item, and its text says which; a related item must be the account's and not the item itself. Both foreign keys to `items` include the account and cascade, so a note never points into another account, and an item's deletion takes its notes and the links to it.
- **A save replaces the list with an identity rule.** `PUT /api/items/{id}` sends the notes in their order, each with its text, its source and its related item. A note whose text and related item are already there keeps its row, with its source and its time. The others are deleted, or written anew with the source the client gives. An edited recognition note therefore becomes the person's statement, and a deleted note leaves nothing behind: the only derived data is the item's embedding, and the next one is built from the notes that remain.
- **The embedding template reads the notes,** as version 3: the name, the category, the colors, then one line per note. A link note renders as its text alone, so that a rename of the other item never makes this item's text stale. The duplicate request carries the notes' texts, and the threshold stays as it is until it is calibrated again ([backlog.md](../backlog.md#duplicate-threshold-not-calibrated-for-template-version-3)).
- **The recognition returns notes,** three to six sentences per item, in place of the description, the tags, the material, the weight and the dimensions.
- **No vectors per note.** A note is found through its item: "I take this bag to the pool" lands in the bag's embedding. Per-note vectors wait for profile notes that no longer fit in a prompt, or items with so many notes that one note's signal drowns in the item's vector.
- **No data migration.** The existing descriptions become no notes. The database is recreated, as the rule for data that no longer fits the model says ([backlog.md](../backlog.md#data-that-no-longer-fits-the-model)).

## Consequences

- **Provenance per statement.** Each note keeps its source and its time, which tell the recognition's guess from the person's words. Nothing writes the source `decluttering` any more, since the search in the chat replaced the sessions that wrote it ([ADR-0036](0036-decluttering-in-the-chat.md)), and the notes that have it keep it.
- **The form is shorter,** and the item dialog shows a list of sentences in place of five fields.
- **The model's reading is the only structure.** Nothing groups the notes by kind, and a question by material is a search, not a filter. A feature that needs a kind puts a word in the text first, and gets a column only when a query needs one.
- **A link note names the other item in its text, and a rename there does not change the note.** The dialog shows the link by its ID, so the current name is one lookup away.
- **Every item is embedded again** when the database is recreated, and the backfill does it for a database that stays.
- **The recognition eval flags an item with fewer than three notes,** instead of a short description.
- **The seed's descriptions became notes,** one per sentence, with a material note where the sentences named none. `backend/seed/README.md` holds the rules.
- **The frontend loses the material icon and chip, the weight chip, the dimensions and the tags,** and gains a notes editor in the form and in the capture preview.
