import type { ItemCategory } from './itemCategory';
import type { ItemDimensions } from './itemDimensions';

export interface Item {
  id: string;
  creationTime: number;
  lastEditedTime: number;
  name: string;
  description: string;
  tags: string[];
  color: string;
  material: string;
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
