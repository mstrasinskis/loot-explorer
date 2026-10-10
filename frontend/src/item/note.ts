import type { components } from '../api/schema.gen';

/**
 * A note as the app saves it, which is the API's input shape: one statement, who wrote it, and the
 * item it links to. An item's notes describe the item, and the person's, the profile, the person.
 */
export type Note = components['schemas']['NoteInput'];

/** The most notes an item has, the item API's limit. */
export const MAX_ITEM_NOTES = 30;

/** The most notes about the person, the profile API's limit. */
export const MAX_PROFILE_NOTES = 100;

/** A note's identity within its list, as the API sees it: its text and its related item. */
export const noteKey = ({ text, relatedItemId }: Note): string => `${relatedItemId ?? ''}\n${text}`;
