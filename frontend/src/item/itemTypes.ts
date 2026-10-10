import type { ItemCategory } from './itemCategory';
import type { ItemColor } from './itemColor';
import type { ItemDimensions } from './itemDimensions';
import type { ItemMaterial } from './itemMaterial';

/** The fields of an item: what the app sends, and what recognition and the editor fill. */
export interface ItemFields {
  name: string;
  description: string;
  tags: string[];
  // 1 to MAX_ITEM_COLORS, each once, the dominant first
  colors: ItemColor[];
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
}

/** What the app saves: the fields and the ID, which the client makes. */
export type ItemToSave = ItemFields & { id: string };

/** A stored item, as the API returns it: with the times and the thumbnail that the server set. */
export interface Item extends ItemToSave {
  creationTime: number;
  lastEditedTime: number;
  thumbnail?: string;
}
