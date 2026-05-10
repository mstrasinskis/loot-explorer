import type { AnnualUsageFrequency } from '../../annualUsageFrequency';
import type { ItemOrientation } from '../../itemOrientation';
import { DEFAULT_ITEM_SIZE, ITEM_SIZES, type ItemSize } from '../../itemSize';
import { DEFAULT_ITEM_COLOR, ITEM_COLORS, type ItemColor } from '../../itemColor';
import { ITEM_SIZE_DISPLAY_NAMES } from '../../labelConstants';
import type { PurchaseDateInput } from '../../itemPurchaseDate';
import type { UsageFrequencyInput } from '../../usageFrequencyInput';
import type { VolumeCompressibility } from '../../itemVolumeEstimate';

export const ITEM_MATERIALS = [
  'plastic',
  'metal',
  'glass',
  'wood',
  'ceramic',
  'paper',
  'rubber',
  'leather',
  'denim',
  'cotton',
  'wool',
  'canvas',
  'synthetic',
  'mixed',
] as const;

export type ItemMaterial = (typeof ITEM_MATERIALS)[number];

export { ITEM_SIZES, DEFAULT_ITEM_SIZE };
export type { ItemSize };
export { ITEM_COLORS, DEFAULT_ITEM_COLOR };
export type { ItemColor };

export const ITEM_SIZE_OPTIONS: ReadonlyArray<{ value: ItemSize; label: string }> = [
  { value: 'XS', label: ITEM_SIZE_DISPLAY_NAMES.XS },
  { value: 'S', label: ITEM_SIZE_DISPLAY_NAMES.S },
  { value: 'M', label: ITEM_SIZE_DISPLAY_NAMES.M },
  { value: 'L', label: ITEM_SIZE_DISPLAY_NAMES.L },
  { value: 'XL', label: ITEM_SIZE_DISPLAY_NAMES.XL },
];

export const ITEM_SIZE_DESCRIPTIONS: Record<ItemSize, string> = {
  XS: 'Palm-sized (Keys, Jewelry, Watch, SD Card)',
  S: 'Handheld (Phone, T-Shirt, Mug, Wallet)',
  M: 'Backpack-sized (Laptop, Shoes, Hoodie, Toaster)',
  L: 'Two-handed lift (Microwave, Chair, Guitar, Suitcase, Bike)',
  XL: 'Furniture/Oversized (Sofa, Fridge, Motorbike)',
};

export interface ItemFormData {
  name: string;
  owner: string;
  description: string;
  size: ItemSize;
  tags: string;
  color: ItemColor;
  material: ItemMaterial;
  purchaseDate: string;
  purchaseDateInput: PurchaseDateInput;
  purchasePrice: string;
  annualUpkeep: string;
  annualUsageFrequency: AnnualUsageFrequency;
  usageFrequencyInput: UsageFrequencyInput;
  storedIn: string;
  isContainer: boolean;
  isPresent: boolean;
  weight: string;
  photo: string;
  // Volume estimate (flat)
  dimensionWidth: string;
  dimensionHeight: string;
  dimensionDepth: string;
  compressibility: VolumeCompressibility | '';
  volumeConfidence: number;
  orientation: ItemOrientation;
}
