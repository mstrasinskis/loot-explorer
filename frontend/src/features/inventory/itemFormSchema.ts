import { DEFAULT_ITEM_SIZE, ITEM_SIZES, type ItemSize } from '../../itemSize';
import { DEFAULT_ITEM_COLOR, ITEM_COLORS, type ItemColor } from '../../itemColor';

export const ITEM_MATERIALS = [
  'plastic',
  'metal',
  'glass',
  'wood',
  'ceramic',
  'paper',
  'rubber',
  'leather',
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
