export const ITEM_MATERIALS = [
  'plastic',
  'metal',
  'glass',
  'wood',
  'leather',
  'denim',
  'cotton',
  'canvas',
  'synthetic',
  'mixed',
] as const;

export type ItemMaterial = (typeof ITEM_MATERIALS)[number];

export interface ItemFormData {
  name: string;
  owner: string;
  description: string;
  tags: string;
  color: string;
  material: ItemMaterial;
  purchaseDate: string;
  purchasePrice: string;
  weight: string;
  photo: string;
}
