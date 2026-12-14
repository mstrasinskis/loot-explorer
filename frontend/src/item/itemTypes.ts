import type { ItemCategory } from './itemCategory';
import type { ItemColor } from './itemColor';
import type { ItemFunction } from './itemFunction';
import type { ItemMark } from './itemMark';
import type { Note } from './note';

/** The fields of an item: what the app sends, and what recognition and the editor fill. */
export interface ItemFields {
  name: string;
  // Up to MAX_ITEM_NOTES, in the order they are shown
  notes: Note[];
  // What the item can do, up to MAX_ITEM_FUNCTIONS, in the order they are shown
  functions: ItemFunction[];
  // 1 to MAX_ITEM_COLORS, each once, the dominant first
  colors: ItemColor[];
  // Unix milliseconds, or UNKNOWN_PURCHASE_DATE_VALUE
  purchaseDate: number;
  // The price, the upkeep and the use are those of one of the item's `quantity`.
  purchasePrice: number;
  annualUpkeep: number;
  // Days between uses, one of DAYS_BETWEEN_USES_OPTIONS. 0 means never.
  daysBetweenUses: number;
  // How many identical things the item stands for, 1 to MAX_ITEM_QUANTITY
  quantity: number;
  // References another item marked as a container. Empty string means no known storage location.
  storedIn: string;
  // Marks this item as a selectable storage location for other items.
  isContainer: boolean;
  category: ItemCategory;
  // What the person says of the item, or null. Only the mark's buttons set it.
  mark: ItemMark | null;
}

/** What the app saves: the fields and the ID, which the client makes. */
export type ItemToSave = ItemFields & { id: string };

/** A stored item, as the API returns it: with the times and the photo's version that the server set. */
export interface Item extends ItemToSave {
  creationTime: number;
  lastEditedTime: number;
  /** Changes with each new photo, the key of its pictures on the device, or null for no photo. */
  photoVersion: string | null;
  /**
   * The version of the photo as it was before its background was blurred, kept until it is
   * restored, or null while the photo is not blurred.
   */
  originalPhotoVersion: string | null;
}
