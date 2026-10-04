import { type DaysBetweenUses, normalizeDaysBetweenUses } from '../../item/daysBetweenUses';
import type { ItemCategory } from '../../item/itemCategory';
import { type ItemColor, normalizeItemColor } from '../../item/itemColor';
import { isItemMaterial, type ItemMaterial } from '../../item/itemMaterial';
import { hasDimensions, UNKNOWN_DIMENSIONS } from '../../item/itemDimensions';
import { UNKNOWN_PURCHASE_DATE_VALUE } from '../../item/itemPurchaseDate';
import type { Item } from '../../item/itemTypes';
import { parseDateInputValue, toDateInputValue } from '../../utils/dateInputUtils';
import { normalizeAnnualUpkeep } from '../../utils/itemCostUtils';

/** The fields that the editor changes. The others, such as the tags, keep their values. */
export type EditableItemFields = Pick<
  Item,
  | 'name'
  | 'description'
  | 'category'
  | 'purchasePrice'
  | 'annualUpkeep'
  | 'purchaseDate'
  | 'daysBetweenUses'
  | 'weight'
  | 'material'
  | 'color'
  | 'dimensionsCm'
>;

/** What the editor's fields hold. A number is the text of its input, empty for none. */
export type ItemDraft = {
  name: string;
  description: string;
  category: ItemCategory;
  purchasePrice: string;
  annualUpkeep: string;
  // The date input's value, empty while the date is unknown
  purchaseDate: string;
  daysBetweenUses: DaysBetweenUses;
  width: string;
  height: string;
  depth: string;
  weight: string;
  material: ItemMaterial;
  color: ItemColor;
};

// Every number field means zero as none, and shows none as an empty input.
const toInput = (value: number): string => (value > 0 ? String(value) : '');

// An empty input means none. The fields' `min` keeps a negative number out.
const fromInput = (value: string): number => Number(value) || 0;

export const buildItemDraft = (item: EditableItemFields): ItemDraft => {
  const isDateUnknown = item.purchaseDate === UNKNOWN_PURCHASE_DATE_VALUE;
  const { width, height, depth } = item.dimensionsCm;
  return {
    name: item.name,
    description: item.description,
    category: item.category,
    purchasePrice: toInput(item.purchasePrice),
    annualUpkeep: toInput(item.annualUpkeep),
    purchaseDate: isDateUnknown ? '' : toDateInputValue(item.purchaseDate),
    daysBetweenUses: normalizeDaysBetweenUses(item.daysBetweenUses),
    width: toInput(width),
    height: toInput(height),
    depth: toInput(depth),
    weight: toInput(item.weight),
    material: isItemMaterial(item.material) ? item.material : 'mixed',
    color: normalizeItemColor(item.color),
  };
};

/** The draft as the fields that the API accepts. */
export const applyItemDraft = (draft: ItemDraft): EditableItemFields => {
  // An empty date input means the date is unknown.
  const purchaseDate = parseDateInputValue(draft.purchaseDate);
  // Dimensions count only as a whole, so a missing one makes them all unknown.
  const dimensions = {
    width: fromInput(draft.width),
    height: fromInput(draft.height),
    depth: fromInput(draft.depth),
  };
  return {
    name: draft.name.trim(),
    description: draft.description.trim(),
    category: draft.category,
    purchasePrice: fromInput(draft.purchasePrice),
    annualUpkeep: normalizeAnnualUpkeep(Number(draft.annualUpkeep)),
    purchaseDate: Number.isNaN(purchaseDate) ? UNKNOWN_PURCHASE_DATE_VALUE : purchaseDate,
    daysBetweenUses: draft.daysBetweenUses,
    weight: fromInput(draft.weight),
    material: draft.material,
    color: draft.color,
    dimensionsCm: hasDimensions(dimensions) ? dimensions : UNKNOWN_DIMENSIONS,
  };
};
