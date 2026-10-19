import { useMemo } from 'react';
import { useAllItems } from '../../item/itemQueries';
import type { Item } from '../../item/itemTypes';

/** The name of an item that a session names and the catalog no longer holds. */
export const UNKNOWN_ITEM = 'A thing no longer in the catalog';

/**
 * The catalog by item ID, for the names and photos of the items that decluttering names, and
 * whether it has loaded.
 */
export const useCatalog = () => {
  const { data, isPending } = useAllItems();
  const itemsById = useMemo(
    () => new Map<string, Item>((data ?? []).map((item) => [item.id, item])),
    [data],
  );
  return { itemsById, loaded: !isPending };
};
