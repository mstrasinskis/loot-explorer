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

const ITEM_MATERIAL_SET: ReadonlySet<string> = new Set(ITEM_MATERIALS);

export const isItemMaterial = (value: string): value is ItemMaterial =>
  ITEM_MATERIAL_SET.has(value);
