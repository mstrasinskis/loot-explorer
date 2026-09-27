import {
  type AnnualUsageFrequency,
  normalizeAnnualUsageFrequency,
} from '../../annualUsageFrequency';
import type { ItemCategory } from '../../itemCategory';
import { type ItemColor, normalizeItemColor } from '../../itemColor';
import { isItemMaterial, type ItemMaterial } from '../../itemMaterial';
import { type PurchaseDateInput, UNKNOWN_PURCHASE_DATE_VALUE } from '../../itemPurchaseDate';
import type { Item } from '../../itemTypes';
import { DEFAULT_VOLUME_ESTIMATE, hasVolumeDimensions } from '../../itemVolumeEstimate';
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
  | 'purchaseDateInput'
  | 'purchaseDate'
  | 'annualUsageFrequency'
  | 'weight'
  | 'material'
  | 'color'
  | 'volumeEstimate'
>;

/** What the editor's fields hold. A number is the text of its input, empty for none. */
export type ItemDraft = {
  name: string;
  description: string;
  category: ItemCategory;
  purchasePrice: string;
  annualUpkeep: string;
  purchaseDateInput: PurchaseDateInput;
  // The date input's value, empty while the date is unknown
  purchaseDate: string;
  annualUsageFrequency: AnnualUsageFrequency;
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
  const { width, height, depth } = item.volumeEstimate.dimensionsCm;
  return {
    name: item.name,
    description: item.description,
    category: item.category,
    purchasePrice: toInput(item.purchasePrice),
    annualUpkeep: toInput(item.annualUpkeep),
    purchaseDateInput: isDateUnknown ? 'unknown' : item.purchaseDateInput,
    purchaseDate: isDateUnknown ? '' : toDateInputValue(item.purchaseDate),
    annualUsageFrequency: normalizeAnnualUsageFrequency(item.annualUsageFrequency),
    width: toInput(width),
    height: toInput(height),
    depth: toInput(depth),
    weight: toInput(item.weight),
    material: isItemMaterial(item.material) ? item.material : 'mixed',
    color: normalizeItemColor(item.color),
  };
};

/** The draft as the fields that the API accepts. */
export const applyItemDraft = (item: EditableItemFields, draft: ItemDraft): EditableItemFields => {
  // A date input left empty means the date is unknown.
  const purchaseDate =
    draft.purchaseDateInput === 'unknown'
      ? UNKNOWN_PURCHASE_DATE_VALUE
      : parseDateInputValue(draft.purchaseDate);
  const isDateUnknown = Number.isNaN(purchaseDate);
  // The editor has no fields for the compressibility and the confidence, so the item keeps them.
  const volumeEstimate = {
    ...item.volumeEstimate,
    dimensionsCm: {
      width: fromInput(draft.width),
      height: fromInput(draft.height),
      depth: fromInput(draft.depth),
    },
  };
  return {
    name: draft.name.trim(),
    description: draft.description.trim(),
    category: draft.category,
    purchasePrice: fromInput(draft.purchasePrice),
    annualUpkeep: normalizeAnnualUpkeep(Number(draft.annualUpkeep)),
    purchaseDateInput: isDateUnknown ? 'unknown' : draft.purchaseDateInput,
    purchaseDate: isDateUnknown ? UNKNOWN_PURCHASE_DATE_VALUE : purchaseDate,
    annualUsageFrequency: draft.annualUsageFrequency,
    weight: fromInput(draft.weight),
    material: draft.material,
    color: draft.color,
    volumeEstimate: hasVolumeDimensions(volumeEstimate) ? volumeEstimate : DEFAULT_VOLUME_ESTIMATE,
  };
};
