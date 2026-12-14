import { apiRequest, apiRequestBlob } from '../api/client';
import { ApiRequestError } from '../api/errors';
import type { components } from '../api/schema.gen';
import { dataUrlToBlob, fileToDataUrl } from '../utils/imageUtils';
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
  quantity: item.quantity,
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
 * The address of the item's thumbnail or full photo of this version, for an `<img>`, which the
 * browser loads with the sign-in's cookie. A new photo has a new version, and so a new address,
 * so the server lets the browser keep each one in its HTTP cache for good.
 */
export const itemPictureUrl = (
  kind: 'thumbnail' | 'photo',
  itemId: string,
  photoVersion: string,
): string => `${itemPath(itemId)}/${kind}?v=${encodeURIComponent(photoVersion)}`;

/**
 * Create or replace the item, and upload its photo unless the photo is empty, with `original`,
 * the photo before its background was blurred, beside a blurred one. The server makes the
 * thumbnail. Returns the item as stored.
 *
 * A new item must exist before its photo. A stored item gets its photo first, so that a failed
 * upload leaves the item as it was.
 */
export const saveItemWithPhoto = async (
  item: ItemToSave,
  photo: Blob | null,
  isStored: boolean,
  original: Blob | null = null,
): Promise<Item> => {
  const path = itemPath(item.id);
  const saveItem = () => apiRequest<ApiItem>(path, { method: 'PUT', json: toItemInput(item) });
  if (photo === null) return saveItem();

  const form = new FormData();
  form.append('image', photo);
  if (original !== null) form.append('original', original);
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

/**
 * Blur the background of the item's photo, which keeps the photo as it was until
 * `restoreItemPhoto()`. A photo of nothing that the model finds gets `nothing_found`.
 */
export const blurItemPhoto = async (itemId: string): Promise<Item> =>
  apiRequest<ApiItem>(`${itemPath(itemId)}/photo/background-blur`, { method: 'POST' });

/** Put the item's photo back as it was before its background was blurred. */
export const restoreItemPhoto = async (itemId: string): Promise<Item> =>
  apiRequest<ApiItem>(`${itemPath(itemId)}/photo/background-blur`, { method: 'DELETE' });

/**
 * The photo as it was before its background was blurred, as a data URL, which the photo's editor
 * turns in place of the blurred one. The route needs the client header, so no `<img>` loads it.
 */
export const getOriginalPhoto = async (itemId: string): Promise<string> =>
  fileToDataUrl(await apiRequestBlob(`${itemPath(itemId)}/original-photo`));

/** Delete the item with its photo. The server empties the `storedIn` of the items it held. */
export const deleteItem = async (itemId: string): Promise<void> => {
  await apiRequest<void>(itemPath(itemId), { method: 'DELETE' });
};

/**
 * The IDs of the stored items that each unsaved item may duplicate, best first, by its key, with
 * what the check cost in cents.
 */
export const findDuplicates = async (
  items: UnsavedItem[],
): Promise<{ candidates: Map<string, string[]>; costCents: number }> => {
  const { results, usage } = await apiRequest<DuplicatesResponse>('/api/items/duplicates', {
    method: 'POST',
    json: { items },
  });
  return {
    candidates: new Map(results.map(({ key, candidates }) => [key, candidates])),
    costCents: usage?.costCents ?? 0,
  };
};
