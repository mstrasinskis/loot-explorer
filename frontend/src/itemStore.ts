import { ApiRequestError, apiRequest, apiRequestBlob } from './api/client';
import type { components } from './api/schema.gen';
import { db, type Item, type ItemDetectedFields } from './db';
import { normalizeAnnualUsageFrequency } from './annualUsageFrequency';
import { normalizeUsageFrequencyInput } from './usageFrequencyInput';
import { normalizeItemCategory } from './itemCategory';
import { normalizeItemIsPresent, normalizeItemPurchasePrice } from './itemPresent';
import { LEGACY_PURCHASE_DATE_INPUT, normalizePurchaseDateInput } from './itemPurchaseDate';
import { normalizeAnnualUpkeep } from './utils/itemCostUtils';
import { dataUrlToBlob, fileToDataUrl } from './utils/imageUtils';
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
  const itemWithoutLegacyState = {
    ...item,
  } as CompleteItemInput & { isDead?: unknown };
  delete itemWithoutLegacyState.isDead;
  const isPresent = normalizeItemIsPresent(item.isPresent);
  const fallbackEditedTime = Number.isFinite(item.creationTime) ? item.creationTime : Date.now();
  const storedIn = normalizeStoredIn(item.storedIn);

  return {
    ...itemWithoutLegacyState,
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
    category: normalizeItemCategory(item.category),
    weight: typeof item.weight === 'number' ? item.weight : 0,
    volumeEstimate: normalizeItemVolumeEstimate(item.volumeEstimate),
    orientation: normalizeItemOrientation(item.orientation),
  };
};

export const normalizeItemForRead = (item: Item): Item => normalizeItem(item);

type ApiItem = components['schemas']['Item'];
type ApiItemInput = components['schemas']['ItemInput'];
type ItemListResponse = components['schemas']['ItemListResponse'];

// The API sends null where `Item` leaves a field out.
const fromApiItem = ({
  longDescription,
  thumbnail,
  annualUsageFrequency,
  usageFrequencyInput,
  detected,
  ...item
}: ApiItem): Item =>
  normalizeItemForRead({
    ...item,
    longDescription: longDescription ?? undefined,
    thumbnail: thumbnail ?? undefined,
    annualUsageFrequency: normalizeAnnualUsageFrequency(annualUsageFrequency),
    usageFrequencyInput: normalizeUsageFrequencyInput(usageFrequencyInput),
    detected: { ...detected, longDescription: detected.longDescription ?? undefined },
  });

// The API rejects unknown fields, so the input names each field it sends.
const toItemInput = (item: Item): ApiItemInput => ({
  name: item.name,
  description: item.description,
  longDescription: item.longDescription ?? null,
  size: item.size,
  tags: item.tags,
  color: item.color,
  material: item.material,
  purchaseDate: item.purchaseDate,
  purchaseDateInput: item.purchaseDateInput,
  purchasePrice: item.purchasePrice,
  annualUpkeep: item.annualUpkeep,
  annualUsageFrequency: item.annualUsageFrequency,
  usageFrequencyInput: item.usageFrequencyInput,
  storedIn: item.storedIn,
  isContainer: item.isContainer,
  isPresent: item.isPresent,
  category: item.category,
  weight: item.weight,
  volumeEstimate: item.volumeEstimate,
  orientation: item.orientation,
  detected: { ...item.detected, longDescription: item.detected.longDescription ?? null },
});

const itemPath = (itemId: string): string => `/api/items/${encodeURIComponent(itemId)}`;

// A malformed ID gets 400, and a path that the ID breaks gets the router's 404.
const isMissingItemError = (error: unknown): boolean =>
  error instanceof ApiRequestError && (error.status === 404 || error.code === 'invalid_request');

export const getItemById = async (itemId: string): Promise<Item | null> => {
  try {
    return fromApiItem(await apiRequest<ApiItem>(itemPath(itemId)));
  } catch (error) {
    if (isMissingItemError(error)) return null;
    throw error;
  }
};

export const getAllItems = async (): Promise<Item[]> => {
  const { items } = await apiRequest<ItemListResponse>('/api/items');
  return items.map(fromApiItem);
};

/** The full photo as a data URL, or null when the item has none. */
export const getItemPhoto = async (itemId: string): Promise<string | null> => {
  try {
    return await fileToDataUrl(await apiRequestBlob(`${itemPath(itemId)}/photo`));
  } catch (error) {
    if (isMissingItemError(error)) return null;
    throw error;
  }
};

/**
 * Create or replace the item, and upload its photo unless the photo is empty. The server makes
 * the thumbnail.
 *
 * A new item must exist before its photo. A stored item gets its photo first, so that a failed
 * upload leaves the item as it was, orientation included.
 */
export const saveItemWithPhoto = async (
  item: Item,
  photo: string,
  isStored: boolean,
): Promise<void> => {
  const path = itemPath(item.id);
  const saveItem = () => apiRequest<ApiItem>(path, { method: 'PUT', json: toItemInput(item) });
  const normalizedPhoto = normalizePhoto(photo);
  if (normalizedPhoto === '') {
    await saveItem();
    return;
  }

  const form = new FormData();
  form.append('image', dataUrlToBlob(normalizedPhoto));
  const savePhoto = () => apiRequest<ApiItem>(`${path}/photo`, { method: 'PUT', body: form });
  if (isStored) {
    await savePhoto();
    await saveItem();
  } else {
    await saveItem();
    await savePhoto();
  }
};

/** Delete the item with its photo. The server empties the `storedIn` of the items it held. */
export const deleteItemWithPhoto = async (itemId: string): Promise<void> => {
  await apiRequest<void>(itemPath(itemId), { method: 'DELETE' });
};

export const clearAllItemData = async (): Promise<void> => {
  await db.transaction('rw', db.items, db.itemPhotos, async () => {
    await db.items.clear();
    await db.itemPhotos.clear();
  });
};
