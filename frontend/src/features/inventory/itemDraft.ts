import { v4 as uuidv4 } from 'uuid';
import { type DaysBetweenUses, normalizeDaysBetweenUses } from '../../item/daysBetweenUses';
import type { ItemCategory } from '../../item/itemCategory';
import type { ItemColor } from '../../item/itemColor';
import { type ItemNote, noteKey } from '../../item/itemNote';
import { UNKNOWN_PURCHASE_DATE_VALUE } from '../../item/itemPurchaseDate';
import type { Item } from '../../item/itemTypes';
import { parseDateInputValue, toDateInputValue } from '../../utils/dateInputUtils';
import { normalizeAnnualUpkeep } from '../../utils/itemCostUtils';

/** The fields that the editor changes. The others, such as the container, keep their values. */
export type EditableItemFields = Pick<
  Item,
  | 'name'
  | 'notes'
  | 'category'
  | 'purchasePrice'
  | 'annualUpkeep'
  | 'purchaseDate'
  | 'daysBetweenUses'
  | 'colors'
>;

/** A note in the editor: the text of its input, and the item's note that it started as, if any. */
export type NoteDraft = {
  // The row's React key, made once, so that a row keeps its input when the rows before it go
  key: string;
  text: string;
  original: ItemNote | null;
};

/** What the editor's fields hold. A number is the text of its input, empty for none. */
export type ItemDraft = {
  name: string;
  notes: NoteDraft[];
  category: ItemCategory;
  purchasePrice: string;
  annualUpkeep: string;
  // The date input's value, empty while the date is unknown
  purchaseDate: string;
  daysBetweenUses: DaysBetweenUses;
  colors: ItemColor[];
};

// Every number field means zero as none, and shows none as an empty input.
const toInput = (value: number): string => (value > 0 ? String(value) : '');

// An empty input means none. The fields' `min` keeps a negative number out.
const fromInput = (value: string): number => Number(value) || 0;

/** An empty note, for the editor's "Add note". */
export const newNoteDraft = (): NoteDraft => ({ key: uuidv4(), text: '', original: null });

export const buildItemDraft = (item: EditableItemFields): ItemDraft => {
  const isDateUnknown = item.purchaseDate === UNKNOWN_PURCHASE_DATE_VALUE;
  return {
    name: item.name,
    notes: item.notes.map((note) => ({ key: uuidv4(), text: note.text, original: note })),
    category: item.category,
    purchasePrice: toInput(item.purchasePrice),
    annualUpkeep: toInput(item.annualUpkeep),
    purchaseDate: isDateUnknown ? '' : toDateInputValue(item.purchaseDate),
    daysBetweenUses: normalizeDaysBetweenUses(item.daysBetweenUses),
    colors: item.colors,
  };
};

/**
 * The notes as the API accepts them. A note whose text stayed is sent as it was, and a new or
 * changed text as the user's, with the link of the note it changed. A blank note is left out, and
 * so is a repeat of an earlier one, which the API refuses.
 */
const applyNoteDrafts = (drafts: NoteDraft[]): ItemNote[] => {
  const notes = new Map<string, ItemNote>();
  for (const { text: input, original } of drafts) {
    const text = input.trim();
    if (text === '') continue;
    const note: ItemNote =
      original !== null && text === original.text
        ? original
        : { text, source: 'user', relatedItemId: original?.relatedItemId ?? null };
    const key = noteKey(note);
    if (!notes.has(key)) notes.set(key, note);
  }
  return [...notes.values()];
};

/** The draft as the fields that the API accepts. */
export const applyItemDraft = (draft: ItemDraft): EditableItemFields => {
  // An empty date input means the date is unknown.
  const purchaseDate = parseDateInputValue(draft.purchaseDate);
  return {
    name: draft.name.trim(),
    notes: applyNoteDrafts(draft.notes),
    category: draft.category,
    purchasePrice: fromInput(draft.purchasePrice),
    annualUpkeep: normalizeAnnualUpkeep(Number(draft.annualUpkeep)),
    purchaseDate: Number.isNaN(purchaseDate) ? UNKNOWN_PURCHASE_DATE_VALUE : purchaseDate,
    daysBetweenUses: draft.daysBetweenUses,
    colors: draft.colors,
  };
};
