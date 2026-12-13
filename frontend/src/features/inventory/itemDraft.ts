import { type DaysBetweenUses, normalizeDaysBetweenUses } from '../../item/daysBetweenUses';
import type { ItemCategory } from '../../item/itemCategory';
import type { ItemColor } from '../../item/itemColor';
import {
  applyFunctionDrafts,
  buildFunctionDrafts,
  type FunctionDraft,
} from '../../item/functionDraft';
import { applyNoteDrafts, buildNoteDrafts, type NoteDraft } from '../../item/noteDraft';
import { UNKNOWN_PURCHASE_DATE_VALUE } from '../../item/itemPurchaseDate';
import type { Item } from '../../item/itemTypes';
import { parseDateInputValue, toDateInputValue } from '../../utils/dateInputUtils';
import { normalizeAnnualUpkeep } from '../../utils/itemCostUtils';

/** The fields that the editor changes. The others, such as the container, keep their values. */
export type EditableItemFields = Pick<
  Item,
  | 'name'
  | 'notes'
  | 'functions'
  | 'category'
  | 'purchasePrice'
  | 'annualUpkeep'
  | 'purchaseDate'
  | 'daysBetweenUses'
  | 'quantity'
  | 'colors'
>;

/** What the editor's fields hold. A number is the text of its input, empty for none. */
export type ItemDraft = {
  name: string;
  notes: NoteDraft[];
  functions: FunctionDraft[];
  category: ItemCategory;
  purchasePrice: string;
  annualUpkeep: string;
  // The date input's value, empty while the date is unknown
  purchaseDate: string;
  daysBetweenUses: DaysBetweenUses;
  // A whole number from 1, which isItemQuantityInput() checks before a save
  quantity: string;
  colors: ItemColor[];
};

// Every number field means zero as none, and shows none as an empty input.
const toInput = (value: number): string => (value > 0 ? String(value) : '');

// An empty input means none. The fields' `min` keeps a negative number out.
const fromInput = (value: string): number => Number(value) || 0;

export const buildItemDraft = (item: EditableItemFields): ItemDraft => {
  const isDateUnknown = item.purchaseDate === UNKNOWN_PURCHASE_DATE_VALUE;
  return {
    name: item.name,
    notes: buildNoteDrafts(item.notes),
    functions: buildFunctionDrafts(item.functions),
    category: item.category,
    purchasePrice: toInput(item.purchasePrice),
    annualUpkeep: toInput(item.annualUpkeep),
    purchaseDate: isDateUnknown ? '' : toDateInputValue(item.purchaseDate),
    daysBetweenUses: normalizeDaysBetweenUses(item.daysBetweenUses),
    quantity: String(item.quantity),
    colors: item.colors,
  };
};

/** The draft as the fields that the API accepts, once its quantity passes isItemQuantityInput(). */
export const applyItemDraft = (draft: ItemDraft): EditableItemFields => {
  // An empty date input means the date is unknown.
  const purchaseDate = parseDateInputValue(draft.purchaseDate);
  return {
    name: draft.name.trim(),
    notes: applyNoteDrafts(draft.notes),
    functions: applyFunctionDrafts(draft.functions),
    category: draft.category,
    purchasePrice: fromInput(draft.purchasePrice),
    annualUpkeep: normalizeAnnualUpkeep(Number(draft.annualUpkeep)),
    purchaseDate: Number.isNaN(purchaseDate) ? UNKNOWN_PURCHASE_DATE_VALUE : purchaseDate,
    daysBetweenUses: draft.daysBetweenUses,
    quantity: Number(draft.quantity.trim()),
    colors: draft.colors,
  };
};
