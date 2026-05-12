import Dexie, { type EntityTable } from 'dexie';
import type { RecognitionModel } from './aiModels';
import { normalizeAnnualUsageFrequency, type AnnualUsageFrequency } from './annualUsageFrequency';
import type { ItemSize } from './itemSize';
import {
  LEGACY_PURCHASE_DATE_INPUT,
  normalizePurchaseDateInput,
  type PurchaseDateInput,
} from './itemPurchaseDate';
import type { ItemCategory } from './itemCategory';
import { normalizeUsageFrequencyInput, type UsageFrequencyInput } from './usageFrequencyInput';
import { DEFAULT_VOLUME_ESTIMATE, type ItemVolumeEstimate } from './itemVolumeEstimate';
import { DEFAULT_ORIENTATION, type ItemOrientation } from './itemOrientation';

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

db.version(6)
  .stores({
    items: 'id, name, creationTime, owner',
    itemPhotos: 'itemId, updatedAt',
    'ai-requests': '++id, timestamp, type',
  })
  .upgrade(async (transaction) => {
    // This schema intentionally breaks compatibility with the old inline-photo item records.
    // If an older local DB exists, wipe it so the app starts from a clean state.
    await transaction.table('items').clear();
    await transaction.table('itemPhotos').clear();
    await transaction.table('ai-requests').clear();
  });

db.version(7)
  .stores({
    items: 'id, name, creationTime, owner',
    itemPhotos: 'itemId, updatedAt',
    'ai-requests': '++id, timestamp, type',
  })
  .upgrade(async (transaction) => {
    await transaction
      .table('items')
      .toCollection()
      .modify((item: Partial<Item>) => {
        item.isPresent = item.isPresent === true;

        if (item.isPresent) {
          item.purchasePrice = 0;
        }
      });
  });

db.version(8)
  .stores({
    items: 'id, name, creationTime, owner',
    itemPhotos: 'itemId, updatedAt',
    'ai-requests': '++id, timestamp, type',
  })
  .upgrade(async (transaction) => {
    await transaction
      .table('items')
      .toCollection()
      .modify((item: Partial<Item>) => {
        item.purchaseDateInput = normalizePurchaseDateInput(
          item.purchaseDateInput,
          LEGACY_PURCHASE_DATE_INPUT,
        );
      });
  });

db.version(9)
  .stores({
    items: 'id, name, creationTime, owner',
    itemPhotos: 'itemId, updatedAt',
    'ai-requests': '++id, timestamp, type',
  })
  .upgrade(async (transaction) => {
    await transaction
      .table('items')
      .toCollection()
      .modify((item: Partial<Item>) => {
        const fallbackTime = typeof item.creationTime === 'number' ? item.creationTime : Date.now();
        item.lastEditedTime =
          typeof item.lastEditedTime === 'number' ? item.lastEditedTime : fallbackTime;
      });
  });

db.version(10).stores({
  items: 'id, name, creationTime, owner',
  itemPhotos: 'itemId, updatedAt',
  'ai-requests': '++id, timestamp, type',
});

db.version(11)
  .stores({
    items: 'id, name, creationTime, owner',
    itemPhotos: 'itemId, updatedAt',
    'ai-requests': '++id, timestamp, type',
  })
  .upgrade(async (transaction) => {
    await transaction
      .table('items')
      .toCollection()
      .modify((item: Partial<Item>) => {
        item.annualUpkeep = 0;
      });
  });

db.version(12)
  .stores({
    items: 'id, name, creationTime, owner',
    itemPhotos: 'itemId, updatedAt',
    'ai-requests': '++id, timestamp, type',
  })
  .upgrade(async (transaction) => {
    await transaction
      .table('items')
      .toCollection()
      .modify((item: Partial<Item>) => {
        item.annualUsageFrequency = normalizeAnnualUsageFrequency(item.annualUsageFrequency);
      });
  });

db.version(13)
  .stores({
    items: 'id, name, creationTime, owner',
    itemPhotos: 'itemId, updatedAt',
    'ai-requests': '++id, timestamp, type',
  })
  .upgrade(async (transaction) => {
    await transaction
      .table('items')
      .toCollection()
      .modify((item: Partial<Item>) => {
        if (!item.category) {
          item.category = 'other';
        }
      });
  });

db.version(14)
  .stores({
    items: 'id, name, creationTime, owner',
    itemPhotos: 'itemId, updatedAt',
    'ai-requests': '++id, timestamp, type',
  })
  .upgrade(async (transaction) => {
    await transaction
      .table('items')
      .toCollection()
      .modify((item: Partial<Item>) => {
        if (!item.usageFrequencyInput) {
          item.usageFrequencyInput = normalizeUsageFrequencyInput(
            item.annualUsageFrequency === 0 ? { mode: 'never' } : { mode: 'stable' },
          );
        }
      });
  });

db.version(15).stores({
  items: 'id, name, creationTime, owner',
  itemPhotos: 'itemId, updatedAt',
  'ai-requests': '++id, timestamp, type',
});

db.version(16).stores({
  items: 'id, name, creationTime, owner',
  itemPhotos: 'itemId, updatedAt',
  'ai-requests': '++id, timestamp, type',
});

db.version(17)
  .stores({
    items: 'id, name, creationTime',
    itemPhotos: 'itemId, updatedAt',
    'ai-requests': '++id, timestamp, type',
  })
  .upgrade(async (tx) => {
    await tx
      .table('items')
      .toCollection()
      .modify((item) => {
        const record = item as Record<string, unknown>;
        delete record.owner;
        if (record.detected && typeof record.detected === 'object') {
          delete (record.detected as Record<string, unknown>).owner;
        }
      });
  });

db.version(18).stores({
  items: 'id, name, creationTime',
  itemPhotos: 'itemId, updatedAt',
  'ai-requests': '++id, timestamp, type',
});

db.version(19)
  .stores({
    items: 'id, name, creationTime',
    itemPhotos: 'itemId, updatedAt',
    'ai-requests': '++id, timestamp, type',
  })
  .upgrade(async (transaction) => {
    await transaction
      .table('items')
      .toCollection()
      .modify((item: Partial<Item>) => {
        if (!item.volumeEstimate) {
          item.volumeEstimate = DEFAULT_VOLUME_ESTIMATE;
        }
      });
  });

db.version(20)
  .stores({
    items: 'id, name, creationTime',
    itemPhotos: 'itemId, updatedAt',
    'ai-requests': '++id, timestamp, type',
  })
  .upgrade(async (transaction) => {
    await transaction
      .table('items')
      .toCollection()
      .modify((item: Partial<Item>) => {
        if (!item.orientation) {
          item.orientation = DEFAULT_ORIENTATION;
        }
      });
  });

db.version(21)
  .stores({
    items: 'id, name, creationTime',
    itemPhotos: 'itemId, updatedAt',
    'ai-requests': '++id, timestamp, type',
  })
  .upgrade(async (transaction) => {
    await transaction
      .table('items')
      .toCollection()
      .modify((item: Partial<Item>) => {
        if (typeof item.weight !== 'number') {
          item.weight = 0;
        }
      });
  });

export { db };
