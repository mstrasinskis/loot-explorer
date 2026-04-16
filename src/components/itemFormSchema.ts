import { DEFAULT_ITEM_SIZE, ITEM_SIZES, type ItemSize } from '../itemSize'
import { DEFAULT_ITEM_COLOR, ITEM_COLORS, type ItemColor } from '../itemColor'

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
  { value: 'XS', label: 'Extra Small — Palm-sized (Keys, Jewelry, Watch, SD Card)' },
  { value: 'S', label: 'Small — Handheld (Phone, T-Shirt, Mug, Wallet)' },
  { value: 'M', label: 'Medium — Backpack-sized (Laptop, Shoes, Hoodie, Toaster)' },
  { value: 'L', label: 'Large — Two-handed lift (Microwave, Chair, Guitar, Suitcase, Bike)' },
  { value: 'XL', label: 'Extra Large — Furniture/Oversized (Sofa, Fridge, Motorbike)' },
];

export interface ItemFormData {
  name: string;
  owner: string;
  description: string;
  size: ItemSize;
  tags: string;
  color: ItemColor;
  material: ItemMaterial;
  purchaseDate: string;
  purchasePrice: string;
  weight: string;
  photo: string;
}
