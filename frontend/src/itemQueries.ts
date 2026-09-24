import {
  keepPreviousData,
  queryOptions,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';
import { useCallback } from 'react';
import type { Item } from './db';
import {
  clearAllItemData,
  deleteItemWithPhoto,
  getAllItemPhotos,
  getAllItems,
  getItemById,
  getItemPhoto,
  getItemPhotosByItemIds,
  saveItemWithPhoto,
} from './itemStore';

// The prefix of every item query key. Every catalog write invalidates it.
export const ITEM_QUERY_KEY = ['items'] as const;

const itemQueryKeys = {
  all: [...ITEM_QUERY_KEY, 'all'] as const,
  byId: (itemId: string) => [...ITEM_QUERY_KEY, 'by-id', itemId] as const,
  photo: (itemId: string) => [...ITEM_QUERY_KEY, 'photo', itemId] as const,
  photosByItemIds: (itemIds: string[]) =>
    [...ITEM_QUERY_KEY, 'photos-by-item-ids', itemIds] as const,
  allPhotos: [...ITEM_QUERY_KEY, 'all-photos'] as const,
};

export const useAllItems = () => useQuery({ queryKey: itemQueryKeys.all, queryFn: getAllItems });

const itemByIdQuery = (itemId: string) =>
  queryOptions({ queryKey: itemQueryKeys.byId(itemId), queryFn: () => getItemById(itemId) });

const itemPhotoQuery = (itemId: string) =>
  queryOptions({ queryKey: itemQueryKeys.photo(itemId), queryFn: () => getItemPhoto(itemId) });

export const useItemById = (itemId: string) => useQuery(itemByIdQuery(itemId));

export const useItemPhoto = (itemId: string) => useQuery(itemPhotoQuery(itemId));

// Loads an item and its photo into the cache before a navigation to its detail view. The view
// then renders from the cache at once, so a view transition captures the item, not a loading
// state. Cached data is used as it is, and the view refetches it after the navigation.
export const usePrefetchItemDetail = () => {
  const queryClient = useQueryClient();

  return useCallback(
    async (itemId: string) => {
      await Promise.all([
        queryClient.ensureQueryData(itemByIdQuery(itemId)),
        queryClient.ensureQueryData(itemPhotoQuery(itemId)),
      ]);
    },
    [queryClient],
  );
};

export const useItemPhotosByItemIds = (itemIds: string[]) =>
  useQuery({
    queryKey: itemQueryKeys.photosByItemIds(itemIds),
    queryFn: () => getItemPhotosByItemIds(itemIds),
    // The list keeps its photos while an added or deleted item changes the key.
    placeholderData: keepPreviousData,
  });

export const useAllItemPhotos = () =>
  useQuery({ queryKey: itemQueryKeys.allPhotos, queryFn: getAllItemPhotos });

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

export const useSaveItemWithPhoto = () =>
  useItemMutation(({ item, photo }: { item: Item; photo: string }) =>
    saveItemWithPhoto(item, photo),
  );

export const useDeleteItemWithPhoto = () => useItemMutation(deleteItemWithPhoto);

export const useClearAllItemData = () => useItemMutation(clearAllItemData);
