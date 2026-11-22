import { apiRequest, apiRequestBlob } from '../api/client';
import { ApiRequestError } from '../api/errors';
import type { components } from '../api/schema.gen';
import { useUserStore } from '../store';
import { dataUrlToBlob, fileToDataUrl } from '../utils/imageUtils';
import { keepPicture, type PictureKind, readPicture } from './itemPictures';
import type { Item, ItemFields, ItemToSave } from './itemTypes';

const normalizePhoto = (photo: string): string => photo.trim();

type ApiItem = components['schemas']['Item'];
type ApiItemInput = components['schemas']['ItemInput'];
type ItemListResponse = components['schemas']['ItemListResponse'];
export type UnsavedItem = components['schemas']['UnsavedItem'];
type DuplicatesResponse = components['schemas']['DuplicatesResponse'];

// The API validates every item it stores, so the app takes its fields as they are.
// The API rejects unknown fields, so the input names each field it sends. A stored note or
// function carries the time it was first saved too, which an input leaves out.
const toItemInput = (item: ItemFields): ApiItemInput => ({
  name: item.name,
  notes: item.notes.map(({ text, source, relatedItemId }) => ({ text, source, relatedItemId })),
  functions: item.functions.map(({ text, source }) => ({ text, source })),
  colors: item.colors,
  purchaseDate: item.purchaseDate,
  purchasePrice: item.purchasePrice,
  annualUpkeep: item.annualUpkeep,
  daysBetweenUses: item.daysBetweenUses,
  storedIn: item.storedIn,
  isContainer: item.isContainer,
  category: item.category,
  mark: item.mark,
});

const itemPath = (itemId: string): string => `/api/items/${encodeURIComponent(itemId)}`;

// A malformed ID gets 400, and a path that the ID breaks gets the router's 404.
const isMissingItemError = (error: unknown): boolean =>
  error instanceof ApiRequestError && (error.status === 404 || error.code === 'invalid_request');

export const getItemById = async (itemId: string): Promise<Item | null> => {
  try {
    return await apiRequest<ApiItem>(itemPath(itemId));
  } catch (error) {
    if (isMissingItemError(error)) return null;
    throw error;
  }
};

export const getAllItems = async (): Promise<Item[]> => {
  const { items } = await apiRequest<ItemListResponse>('/api/items');
  return items;
};

/**
 * The item's thumbnail or full photo of this version as a data URL, which the page's Content
 * Security Policy allows: from the device when it holds it, or else from the API, and then kept.
 */
export const getItemPicture = async (
  kind: PictureKind,
  itemId: string,
  version: string,
): Promise<string> => {
  const kept = await readPicture(kind, itemId, version);
  if (kept) return fileToDataUrl(kept);
  const secret = useUserStore.getState().signInSecret;
  const picture = await apiRequestBlob(`${itemPath(itemId)}/${kind}`);
  // A sign-out meanwhile has emptied the store, which must stay empty.
  if (useUserStore.getState().signInSecret === secret) {
    await keepPicture(kind, itemId, version, picture);
  }
  return fileToDataUrl(picture);
};

/**
 * Create or replace the item, and upload its photo unless the photo is empty. The server makes
 * the thumbnail. Returns the item as stored.
 *
 * A new item must exist before its photo. A stored item gets its photo first, so that a failed
 * upload leaves the item as it was.
 */
export const saveItemWithPhoto = async (
  item: ItemToSave,
  photo: Blob | null,
  isStored: boolean,
): Promise<Item> => {
  const path = itemPath(item.id);
  const saveItem = () => apiRequest<ApiItem>(path, { method: 'PUT', json: toItemInput(item) });
  if (photo === null) return saveItem();

  const form = new FormData();
  form.append('image', photo);
  const savePhoto = () => apiRequest<ApiItem>(`${path}/photo`, { method: 'PUT', body: form });
  if (isStored) {
    await savePhoto();
    return saveItem();
  }
  await saveItem();
  return savePhoto();
};

/** The photo to upload, from a data URL, or null for none. */
export const photoToUpload = (photo: string): Blob | null => {
  const normalizedPhoto = normalizePhoto(photo);
  return normalizedPhoto === '' ? null : dataUrlToBlob(normalizedPhoto);
};

/** Delete the item with its photo. The server empties the `storedIn` of the items it held. */
export const deleteItem = async (itemId: string): Promise<void> => {
  await apiRequest<void>(itemPath(itemId), { method: 'DELETE' });
};

/** The IDs of the stored items that each unsaved item may duplicate, best first, by its key. */
export const findDuplicates = async (items: UnsavedItem[]): Promise<Map<string, string[]>> => {
  const { results } = await apiRequest<DuplicatesResponse>('/api/items/duplicates', {
    method: 'POST',
    json: { items },
  });
  return new Map(results.map(({ key, candidates }) => [key, candidates]));
};
