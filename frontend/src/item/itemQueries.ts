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
  photoToUpload,
  saveItemWithPhoto,
  type UnsavedItem,
} from './itemApi';
import type { ItemMark } from './itemMark';
import type { Item, ItemToSave } from './itemTypes';

// The prefix of every item query key. Every catalog write invalidates it.
const ITEM_QUERY_KEY = ['items'] as const;

const itemQueryKeys = {
  all: [...ITEM_QUERY_KEY, 'all'] as const,
  byId: (itemId: string) => [...ITEM_QUERY_KEY, 'by-id', itemId] as const,
  duplicates: (items: UnsavedItem[]) => [...ITEM_QUERY_KEY, 'duplicates', items] as const,
};

/** Fetch every item query again, after a write outside the item API, such as the assistant's. */
export const invalidateItems = (queryClient: QueryClient) =>
  queryClient.invalidateQueries({ queryKey: ITEM_QUERY_KEY });

/**
 * The whole catalog, without its pictures. Every catalog write in this tab invalidates it, so it
 * goes stale only for a change made on another device.
 */
export const useAllItems = () =>
  useQuery({ queryKey: itemQueryKeys.all, queryFn: getAllItems, staleTime: 5 * 60_000 });

export const useItemById = (itemId: string) =>
  useQuery({ queryKey: itemQueryKeys.byId(itemId), queryFn: () => getItemById(itemId) });

/**
 * The stored items that each of `items` may duplicate. An edit asks again, and the previous result
 * stays until the new one arrives.
 *
 * A duplicate check is a billed model call. It stays fresh until a catalog write invalidates it,
 * because with the default `staleTime` a window that regains focus would repeat it. `onBilled`
 * gets the cost in cents of each check that the server answered, and none for a cached result.
 */
export const useDuplicateCheck = (
  items: UnsavedItem[],
  enabled: boolean,
  onBilled: (costCents: number) => void,
) =>
  useQuery({
    queryKey: itemQueryKeys.duplicates(items),
    queryFn: async () => {
      const { candidates, costCents } = await findDuplicates(items);
      onBilled(costCents);
      return candidates;
    },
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
  /** The photo as a data URL, the stored one's address as it was, or empty to leave it. */
  photo: string;
  /**
   * A stored item's photo, its address from `itemPictureUrl()`, null for none; undefined for a
   * new item.
   */
  storedPhoto?: string | null;
};

export const useSaveItemWithPhoto = () =>
  useItemMutation(async ({ item, photo, storedPhoto }: SaveItemVariables) => {
    // An unchanged photo is not uploaded again.
    const upload = photo === storedPhoto ? null : photoToUpload(photo);
    await saveItemWithPhoto(item, upload, storedPhoto !== undefined);
  });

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
