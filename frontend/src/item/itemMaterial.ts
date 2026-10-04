import type { components } from '../api/schema.gen';

/** The catalog's materials, the contract's list. */
export type ItemMaterial = components['schemas']['Item']['material'];

// Keyed by the contract's union, so a material missing here fails `tsc`. The picker shows the
// materials in this order.
export const ITEM_MATERIAL_LABELS: Record<ItemMaterial, string> = {
  plastic: 'Plastic',
  metal: 'Metal',
  glass: 'Glass',
  wood: 'Wood',
  ceramic: 'Ceramic',
  paper: 'Paper',
  rubber: 'Rubber',
  leather: 'Leather',
  cotton: 'Cotton',
  wool: 'Wool',
  canvas: 'Canvas',
  synthetic: 'Synthetic',
  mixed: 'Mixed',
};

export const ITEM_MATERIALS = Object.keys(ITEM_MATERIAL_LABELS) as ItemMaterial[];
