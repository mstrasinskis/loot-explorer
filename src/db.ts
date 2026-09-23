import Dexie, { type EntityTable } from 'dexie';
import type { RecognitionModel } from './aiModels';
import type { AnnualUsageFrequency } from './annualUsageFrequency';
import type { ItemSize } from './itemSize';
import type { PurchaseDateInput } from './itemPurchaseDate';
import type { ItemCategory } from './itemCategory';
import type { UsageFrequencyInput } from './usageFrequencyInput';
import type { ItemVolumeEstimate } from './itemVolumeEstimate';
import type { ItemOrientation } from './itemOrientation';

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
  annualUsageFrequency: AnnualUsageFrequency;
  longDescription?: string;
  usageFrequencyInput: UsageFrequencyInput;
  // References another item marked as a container. Empty string means no known storage location.
  storedIn: string;
  // Marks this item as a selectable storage location for other items.
  isContainer: boolean;
  isPresent: boolean;
  category: ItemCategory;
  weight: number;
  volumeEstimate: ItemVolumeEstimate;
  orientation: ItemOrientation;
  thumbnail?: string;
  detected: ItemDetectedFields;
}

// Subset of Item fields that the AI detection snapshot tracks.
// Derived from Item so any relevant field additions stay in sync.
type ItemDetectedFieldKeys =
  | 'name'
  | 'description'
  | 'longDescription'
  | 'size'
  | 'tags'
  | 'color'
  | 'material'
  | 'weight'
  | 'category'
  | 'orientation';

export type ItemDetectedFields = Pick<Item, ItemDetectedFieldKeys>;

export interface ItemPhoto {
  itemId: string;
  photo: string;
  thumbnail?: string;
  updatedAt: number;
}

export interface AiRequestMeta {
  id?: number;
  timestamp: number;
  type: 'recognition';
  model: RecognitionModel;
  requestSize: number;
  response: string;
  tokens: Record<string, unknown> | null;
  cents: number;
}

const db = new Dexie('SaccusDB') as Dexie & {
  items: EntityTable<Item, 'id'>;
  itemPhotos: EntityTable<ItemPhoto, 'itemId'>;
  'ai-requests': EntityTable<AiRequestMeta, 'id'>;
};

const DATABASE_STORES = {
  items: 'id, name, creationTime',
  itemPhotos: 'itemId, updatedAt',
  'ai-requests': '++id, timestamp, type',
};

db.version(22).stores(DATABASE_STORES);

db.version(23)
  .stores(DATABASE_STORES)
  .upgrade((transaction) =>
    transaction
      .table('items')
      .toCollection()
      .modify((item: { isDead?: unknown }) => {
        delete item.isDead;
      }),
  );

export { db };
