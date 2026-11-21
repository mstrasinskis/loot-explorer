import {
  keepPreviousData,
  partialMatchKey,
  type QueryClient,
  type QueryKey,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';
import {
  deleteItem,
  findDuplicates,
  getAllItems,
  getItemById,
  getItemPicture,
  photoToUpload,
  saveItemWithPhoto,
  type UnsavedItem,
} from './itemApi';
import { keepPicture, type PictureKind, prunePictures } from './itemPictures';
import type { ItemMark } from './itemMark';
import type { Item, ItemToSave } from './itemTypes';

// The prefix of every item query key. Every catalog write invalidates it.
const ITEM_QUERY_KEY = ['items'] as const;

const itemQueryKeys = {
  all: [...ITEM_QUERY_KEY, 'all'] as const,
  byId: (itemId: string) => [...ITEM_QUERY_KEY, 'by-id', itemId] as const,
  duplicates: (items: UnsavedItem[]) => [...ITEM_QUERY_KEY, 'duplicates', items] as const,
  // Outside `ITEM_QUERY_KEY`, so that saving an item's fields does not load its pictures again.
  // A new photo has a new version, and so new keys.
  picture: (kind: PictureKind, itemId: string, photoVersion: string | null) =>
    ['item-pictures', kind, itemId, photoVersion] as const,
};

/** Fetch every item query again, after a write outside the item API, such as the assistant's. */
export const invalidateItems = (queryClient: QueryClient) =>
  queryClient.invalidateQueries({ queryKey: ITEM_QUERY_KEY });

/**
 * The whole catalog, without its pictures. Every catalog write in this tab invalidates it, so it
 * goes stale only for a change made on another device. Each load deletes the pictures on the
 * device that no item shows any more.
 */
export const useAllItems = () =>
  useQuery({
    queryKey: itemQueryKeys.all,
    queryFn: async () => {
      const items = await getAllItems();
      void prunePictures(items);
      return items;
    },
    staleTime: 5 * 60_000,
  });

export const useItemById = (itemId: string) =>
  useQuery({ queryKey: itemQueryKeys.byId(itemId), queryFn: () => getItemById(itemId) });

// A version's picture never changes, so its query never goes stale. No version, no photo.
const useItemPicture = (
  kind: PictureKind,
  itemId: string,
  photoVersion: string | null | undefined,
  enabled: boolean,
) =>
  useQuery({
    queryKey: itemQueryKeys.picture(kind, itemId, photoVersion ?? null),
    queryFn: () => (photoVersion ? getItemPicture(kind, itemId, photoVersion) : null),
    enabled: enabled && photoVersion !== undefined,
    staleTime: Infinity,
  });

/**
 * The item's thumbnail as a data URL, from the device or the API, once `enabled`, such as when it
 * scrolls into view, or null for an item without a photo.
 */
export const useItemThumbnail = (itemId: string, photoVersion: string | null, enabled: boolean) =>
  useItemPicture('thumbnail', itemId, photoVersion, enabled);

/**
 * The item's full photo as a data URL, from the device or the API, or null for an item without
 * one. It waits while the version is undefined, until the item has loaded.
 */
export const useItemPhoto = (itemId: string, photoVersion: string | null | undefined) =>
  useItemPicture('photo', itemId, photoVersion, true);

/**
 * The stored items that each of `items` may duplicate. An edit asks again, and the previous result
 * stays until the new one arrives.
 *
 * A duplicate check is a billed model call. It stays fresh until a catalog write invalidates it,
 * because with the default `staleTime` a window that regains focus would repeat it.
 */
export const useDuplicateCheck = (items: UnsavedItem[], enabled: boolean) =>
  useQuery({
    queryKey: itemQueryKeys.duplicates(items),
    queryFn: () => findDuplicates(items),
    enabled: enabled && items.length > 0,
    staleTime: Infinity,
    placeholderData: keepPreviousData,
  });

const useItemMutation = <TVariables = void>(
  mutationFn: (variables: TVariables) => Promise<void>,
  // For a delete: the key of the deleted item's queries, which a successful delete leaves out.
  getDeletedItemKey?: (variables: TVariables) => QueryKey,
) => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn,
    // The promise is not returned, so a caller that saves several items in a row does not wait
    // for a refetch after each one.
    onSettled: (_data, error, variables) => {
      // A failed delete may still have removed the item, so then its queries are refetched too.
      const deletedItemKey = error === null ? getDeletedItemKey?.(variables) : undefined;
      void queryClient.invalidateQueries({
        queryKey: ITEM_QUERY_KEY,
        predicate: (query) =>
          deletedItemKey === undefined || !partialMatchKey(query.queryKey, deletedItemKey),
      });
    },
  });
};

type SaveItemVariables = {
  item: ItemToSave;
  /** The photo as a data URL, or empty to leave the stored one. */
  photo: string;
  /** A stored item's photo as `useItemPhoto()` loaded it, null for none; undefined for a new item. */
  storedPhoto?: string | null;
};

export const useSaveItemWithPhoto = () => {
  const queryClient = useQueryClient();

  return useItemMutation(async ({ item, photo, storedPhoto }: SaveItemVariables) => {
    // An unchanged photo is not uploaded again.
    const upload = photo === storedPhoto ? null : photoToUpload(photo);
    const saved = await saveItemWithPhoto(item, upload, storedPhoto !== undefined);
    // The device has the new photo already, so it is not downloaded again. The thumbnail is the
    // server's.
    if (upload !== null && saved.photoVersion !== null) {
      queryClient.setQueryData(itemQueryKeys.picture('photo', item.id, saved.photoVersion), photo);
      void keepPicture('photo', item.id, saved.photoVersion, upload);
    }
  });
};

/**
 * Set the item's mark, or clear it with null. The item's queries show the mark at once, and the
 * refetch after the save shows what the server holds, the old mark again when the save failed.
 */
export const useSetItemMark = () => {
  const queryClient = useQueryClient();

  return useItemMutation(async ({ item, mark }: { item: Item; mark: ItemMark | null }) => {
    const marked = (stored: Item): Item => (stored.id === item.id ? { ...stored, mark } : stored);
    queryClient.setQueryData<Item[]>(itemQueryKeys.all, (items) => items?.map(marked));
    queryClient.setQueryData<Item | null>(itemQueryKeys.byId(item.id), (stored) =>
      stored ? marked(stored) : stored,
    );
    await saveItemWithPhoto({ ...item, mark }, null, true);
  });
};

// The deleted item's page is still open when the delete succeeds, and a refetch of its query would
// get 404. Its queries stay in the cache until they are garbage collected: removed while the page
// still observes them, they can make it fetch again.
export const useDeleteItem = () => useItemMutation(deleteItem, itemQueryKeys.byId);
