import type { components } from '../api/schema.gen';

/** A note of an item, as the app saves it: one statement, who wrote it, and the item it links to. */
export type ItemNote = components['schemas']['NoteInput'];

/** The most notes an item has, the item API's limit. */
export const MAX_ITEM_NOTES = 30;

/** A note's identity within its item, as the API sees it: its text and its related item. */
export const noteKey = ({ text, relatedItemId }: ItemNote): string =>
  `${relatedItemId ?? ''}\n${text}`;
