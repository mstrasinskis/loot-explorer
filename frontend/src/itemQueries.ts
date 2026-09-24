import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { Item } from './db';
import {
  clearAllItemData,
  deleteItemWithPhoto,
  getAllItems,
  getItemById,
  getItemPhoto,
  saveItemWithPhoto,
} from './itemStore';

// The prefix of every item query key. Every catalog write invalidates it.
export const ITEM_QUERY_KEY = ['items'] as const;

const itemQueryKeys = {
  all: [...ITEM_QUERY_KEY, 'all'] as const,
  byId: (itemId: string) => [...ITEM_QUERY_KEY, 'by-id', itemId] as const,
  // Outside `ITEM_QUERY_KEY`, so that saving an item's fields does not download its photo again.
  // A photo upload updates this cache itself.
  photo: (itemId: string) => ['item-photos', itemId] as const,
};

export const useAllItems = () => useQuery({ queryKey: itemQueryKeys.all, queryFn: getAllItems });

export const useItemById = (itemId: string) =>
  useQuery({ queryKey: itemQueryKeys.byId(itemId), queryFn: () => getItemById(itemId) });

export const useItemPhoto = (itemId: string) =>
  useQuery({ queryKey: itemQueryKeys.photo(itemId), queryFn: () => getItemPhoto(itemId) });

const useItemMutation = <TVariables = void>(
  mutationFn: (variables: TVariables) => Promise<void>,
) => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn,
    // The promise is not returned, so a caller that saves several items in a row does not wait
    // for a refetch after each one.
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ITEM_QUERY_KEY });
    },
  });
};

export const useSaveItemWithPhoto = () => {
  const queryClient = useQueryClient();

  return useItemMutation(async ({ item, photo }: { item: Item; photo: string }) => {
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

export const useDeleteItemWithPhoto = () => useItemMutation(deleteItemWithPhoto);

export const useClearAllItemData = () => useItemMutation(clearAllItemData);
