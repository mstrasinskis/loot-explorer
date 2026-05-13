import { db, type Item, type ItemDetectedFields, type ItemPhoto } from './db';
import { normalizeAnnualUsageFrequency } from './annualUsageFrequency';
import { normalizeUsageFrequencyInput } from './usageFrequencyInput';
import { normalizeItemCategory } from './itemCategory';
import { THUMBNAIL_IMAGE_SIZE } from './constants';
import { normalizeItemIsPresent, normalizeItemPurchasePrice } from './itemPresent';
import { LEGACY_PURCHASE_DATE_INPUT, normalizePurchaseDateInput } from './itemPurchaseDate';
import { normalizeAnnualUpkeep } from './utils/itemCostUtils';
import { resizeImage } from './utils/imageUtils';
import {
  NO_STORED_IN_CONTAINER,
  normalizeIsContainer,
  normalizeStoredIn,
} from './itemStorageLocation';
import { normalizeItemVolumeEstimate } from './itemVolumeEstimate';
import { normalizeItemOrientation } from './itemOrientation';

const normalizePhoto = (photo: string): string => photo.trim();

type CompleteItemInput = Omit<Item, 'detected'> & {
  detected: ItemDetectedFields;
};

export const createDetectedSnapshot = (item: Omit<Item, 'detected'>): ItemDetectedFields => ({
  name: item.name,
  description: item.description,
  longDescription: item.longDescription,
  size: item.size,
  tags: [...item.tags],
  color: item.color,
  material: item.material,
  weight: item.weight,
  category: item.category,
  orientation: normalizeItemOrientation(item.orientation),
});

const normalizeItem = (item: CompleteItemInput): Item => {
  const isPresent = normalizeItemIsPresent(item.isPresent);
  const fallbackEditedTime = Number.isFinite(item.creationTime) ? item.creationTime : Date.now();
  const storedIn = normalizeStoredIn(item.storedIn);

  return {
    ...item,
    isPresent,
    detected: {
      ...item.detected,
      tags: [...item.detected.tags],
    },
    lastEditedTime: Number.isFinite(item.lastEditedTime) ? item.lastEditedTime : fallbackEditedTime,
    purchaseDateInput: normalizePurchaseDateInput(
      item.purchaseDateInput,
      LEGACY_PURCHASE_DATE_INPUT,
    ),
    purchasePrice: normalizeItemPurchasePrice(item.purchasePrice, isPresent),
    annualUpkeep: normalizeAnnualUpkeep(item.annualUpkeep),
    annualUsageFrequency: normalizeAnnualUsageFrequency(item.annualUsageFrequency),
    usageFrequencyInput: normalizeUsageFrequencyInput(item.usageFrequencyInput),
    storedIn: storedIn === item.id ? NO_STORED_IN_CONTAINER : storedIn,
    isContainer: normalizeIsContainer(item.isContainer),
    isDead: item.isDead === true,
    category: normalizeItemCategory(item.category),
    weight: typeof item.weight === 'number' ? item.weight : 0,
    volumeEstimate: normalizeItemVolumeEstimate(item.volumeEstimate),
    orientation: normalizeItemOrientation(item.orientation),
  };
};

export const normalizeItemForRead = (item: Item): Item => normalizeItem(item);

export const getItemById = async (itemId: string): Promise<Item | null> => {
  const item = await db.items.get(itemId);
  return item ? normalizeItemForRead(item) : null;
};

export const getAllItems = async (): Promise<Item[]> => {
  const items = await db.items.toArray();
  return Promise.all(items.map((item) => normalizeItemForRead(item)));
};

const createThumbnail = async (photo: string): Promise<string> =>
  resizeImage(photo, THUMBNAIL_IMAGE_SIZE);

const scheduleThumbnailMigration = (
  photoRecord: ItemPhoto,
  normalizedPhoto: string,
  thumbnail: string,
): void => {
  setTimeout(() => {
    void db
      .transaction('rw', db.items, db.itemPhotos, async () => {
        await db.itemPhotos.update(photoRecord.itemId, {
          photo: normalizedPhoto,
          thumbnail,
        });
        await db.items.update(photoRecord.itemId, { thumbnail });
      })
      .catch((error) => {
        console.error('Failed to persist item thumbnail migration:', error);
      });
  }, 0);
};

const ensureItemPhotoThumbnail = async (photoRecord: ItemPhoto): Promise<ItemPhoto> => {
  const normalizedPhoto = normalizePhoto(photoRecord.photo);
  const hasThumbnail =
    typeof photoRecord.thumbnail === 'string' && photoRecord.thumbnail.trim() !== '';

  if (normalizedPhoto === '' || hasThumbnail) {
    return photoRecord;
  }

  const thumbnail = await createThumbnail(normalizedPhoto);
  scheduleThumbnailMigration(photoRecord, normalizedPhoto, thumbnail);

  return {
    ...photoRecord,
    photo: normalizedPhoto,
    thumbnail,
  };
};

export const getItemPhoto = async (itemId: string): Promise<ItemPhoto | null> => {
  const photoRecord = await db.itemPhotos.get(itemId);
  return photoRecord ? ensureItemPhotoThumbnail(photoRecord) : null;
};

export const getItemPhotosByItemIds = async (itemIds: string[]): Promise<ItemPhoto[]> => {
  if (itemIds.length === 0) {
    return [];
  }

  const photoRecords = await db.itemPhotos.where('itemId').anyOf(itemIds).toArray();
  return Promise.all(photoRecords.map((photoRecord) => ensureItemPhotoThumbnail(photoRecord)));
};

export const getAllItemPhotos = async (): Promise<ItemPhoto[]> => {
  const photoRecords = await db.itemPhotos.toArray();
  return Promise.all(photoRecords.map((photoRecord) => ensureItemPhotoThumbnail(photoRecord)));
};

export const saveItemWithPhoto = async (item: Item, photo: string): Promise<void> => {
  const normalizedPhoto = normalizePhoto(photo);
  const thumbnail = normalizedPhoto === '' ? undefined : await createThumbnail(normalizedPhoto);

  await db.transaction('rw', db.items, db.itemPhotos, async () => {
    const existingItem = await db.items.get(item.id);
    const normalizedItem = normalizeItem({
      ...item,
      detected: existingItem
        ? existingItem.detected
        : (item.detected ?? createDetectedSnapshot(item)),
      thumbnail,
      lastEditedTime: existingItem ? Date.now() : item.creationTime,
    });

    await db.items.put(normalizedItem);

    if (normalizedPhoto !== '') {
      const photoRecord: ItemPhoto = {
        itemId: normalizedItem.id,
        photo: normalizedPhoto,
        thumbnail,
        updatedAt: Date.now(),
      };
      await db.itemPhotos.put(photoRecord);
    } else {
      await db.itemPhotos.delete(normalizedItem.id);
    }
  });
};

export const deleteItemWithPhoto = async (itemId: string): Promise<void> => {
  await db.transaction('rw', db.items, db.itemPhotos, async () => {
    await db.items.toCollection().modify((item) => {
      if (normalizeStoredIn(item.storedIn) === itemId) {
        item.storedIn = NO_STORED_IN_CONTAINER;
      }
    });
    await db.items.delete(itemId);
    await db.itemPhotos.delete(itemId);
  });
};

export const retireItem = async (itemId: string): Promise<void> => {
  await db.items.update(itemId, { isDead: true, lastEditedTime: Date.now() });
};

export const resurrectItem = async (itemId: string): Promise<void> => {
  await db.items.update(itemId, { isDead: false, lastEditedTime: Date.now() });
};

export const clearAllItemData = async (): Promise<void> => {
  await db.transaction('rw', db.items, db.itemPhotos, async () => {
    await db.items.clear();
    await db.itemPhotos.clear();
  });
};
