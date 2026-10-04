import type { ItemCategory } from './itemCategory';
import type { ItemColor } from './itemColor';
import type { ItemDimensions } from './itemDimensions';
import type { ItemMaterial } from './itemMaterial';

export interface Item {
  id: string;
  creationTime: number;
  lastEditedTime: number;
  name: string;
  description: string;
  tags: string[];
  color: ItemColor;
  material: ItemMaterial;
  // Unix milliseconds, or UNKNOWN_PURCHASE_DATE_VALUE
  purchaseDate: number;
  purchasePrice: number;
  annualUpkeep: number;
  // Days between uses, one of DAYS_BETWEEN_USES_OPTIONS. 0 means never.
  daysBetweenUses: number;
  // References another item marked as a container. Empty string means no known storage location.
  storedIn: string;
  // Marks this item as a selectable storage location for other items.
  isContainer: boolean;
  category: ItemCategory;
  weight: number;
  dimensionsCm: ItemDimensions;
  thumbnail?: string;
}
