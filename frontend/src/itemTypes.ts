import type { ItemSize } from './itemSize';
import type { PurchaseDateInput } from './itemPurchaseDate';
import type { ItemCategory } from './itemCategory';
import type { ItemVolumeEstimate } from './itemVolumeEstimate';

export interface Item {
  id: string;
  creationTime: number;
  lastEditedTime: number;
  name: string;
  description: string;
  size: ItemSize;
  tags: string[];
  color: string;
  material: string;
  purchaseDate: number;
  purchaseDateInput: PurchaseDateInput;
  purchasePrice: number;
  annualUpkeep: number;
  // Days between uses, one of ANNUAL_USAGE_FREQUENCY_OPTIONS. 0 means never.
  annualUsageFrequency: number;
  // References another item marked as a container. Empty string means no known storage location.
  storedIn: string;
  // Marks this item as a selectable storage location for other items.
  isContainer: boolean;
  category: ItemCategory;
  weight: number;
  volumeEstimate: ItemVolumeEstimate;
  thumbnail?: string;
}
