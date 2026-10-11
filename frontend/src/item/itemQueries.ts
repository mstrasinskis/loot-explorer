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
  getItemPhoto,
  saveItemWithPhoto,
  type UnsavedItem,
} from './itemApi';
import type { ItemToSave } from './itemTypes';

// The prefix of every item query key. Every catalog write invalidates it.
const ITEM_QUERY_KEY = ['items'] as const;

const itemQueryKeys = {
  all: [...ITEM_QUERY_KEY, 'all'] as const,
  byId: (itemId: string) => [...ITEM_QUERY_KEY, 'by-id', itemId] as const,
  duplicates: (items: UnsavedItem[]) => [...ITEM_QUERY_KEY, 'duplicates', items] as const,
  // Outside `ITEM_QUERY_KEY`, so that saving an item's fields does not download its photo again.
  // A photo upload updates this cache itself.
  photo: (itemId: string) => ['item-photos', itemId] as const,
};

/** Fetch every item query again, after a write outside the item API, such as a trial's note. */
export const invalidateItems = (queryClient: QueryClient) =>
  queryClient.invalidateQueries({ queryKey: ITEM_QUERY_KEY });

export const useAllItems = () => useQuery({ queryKey: itemQueryKeys.all, queryFn: getAllItems });

export const useItemById = (itemId: string) =>
  useQuery({ queryKey: itemQueryKeys.byId(itemId), queryFn: () => getItemById(itemId) });

export const useItemPhoto = (itemId: string) =>
  useQuery({ queryKey: itemQueryKeys.photo(itemId), queryFn: () => getItemPhoto(itemId) });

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

export const useSaveItemWithPhoto = () => {
  const queryClient = useQueryClient();

  return useItemMutation(async ({ item, photo }: { item: ItemToSave; photo: string }) => {
    const photoKey = itemQueryKeys.photo(item.id);
    // Only a stored item has its photo loaded, as a data URL or null.
    const storedPhoto = queryClient.getQueryData<string | null>(photoKey);
    // An unchanged photo is not uploaded again.
    const isNewPhoto = photo.trim() !== '' && photo !== storedPhoto;
    try {
      await saveItemWithPhoto(item, isNewPhoto ? photo : '', storedPhoto !== undefined);
    } catch (error) {
      // The photo may have reached the server before the other request failed.
      if (isNewPhoto) void queryClient.invalidateQueries({ queryKey: photoKey });
      throw error;
    }
    if (isNewPhoto) queryClient.setQueryData(photoKey, photo);
  });
};

// The deleted item's page is still open when the delete succeeds, and a refetch of its query would
// get 404. Its queries stay in the cache until they are garbage collected: removed while the page
// still observes them, they can make it fetch again.
export const useDeleteItem = () => useItemMutation(deleteItem, itemQueryKeys.byId);
