import { v4 as uuidv4 } from 'uuid';
import { type Note, noteKey } from './note';

/** A note in an editor: the text of its input, and the saved note that it started as, if any. */
export type NoteDraft = {
  // The row's React key, made once, so that a row keeps its input when the rows before it go
  key: string;
  text: string;
  original: Note | null;
};

/** An empty note, for an editor's "Add a note". */
export const newNoteDraft = (): NoteDraft => ({ key: uuidv4(), text: '', original: null });

/** The notes as an editor starts from them. */
export const buildNoteDrafts = (notes: Note[]): NoteDraft[] =>
  notes.map((note) => ({ key: uuidv4(), text: note.text, original: note }));

/**
 * The notes as the API accepts them. A note whose text stayed is sent as it was, and a new or
 * changed text as the user's, with the link of the note it changed. A blank note is left out, and
 * so is a repeat of an earlier one, which the API refuses.
 */
export const applyNoteDrafts = (drafts: NoteDraft[]): Note[] => {
  const notes = new Map<string, Note>();
  for (const { text: input, original } of drafts) {
    const text = input.trim();
    if (text === '') continue;
    const note: Note =
      original !== null && text === original.text
        ? original
        : { text, source: 'user', relatedItemId: original?.relatedItemId ?? null };
    const key = noteKey(note);
    if (!notes.has(key)) notes.set(key, note);
  }
  return [...notes.values()];
};
