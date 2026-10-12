import { useCallback, useMemo } from 'react';
import { useAllItems } from '../../item/itemQueries';
import type { Item } from '../../item/itemTypes';
import type { DeclutteringGroup } from './declutteringApi';

/** A number of things, such as "1 thing" or "5 things". */
export const things = (count: number): string => `${count} ${count === 1 ? 'thing' : 'things'}`;

/**
 * The catalog by item ID, for the names and photos of the groups' items; `itemsOf`, a group's
 * items still in the catalog in the group's order, or null while the catalog loads; and whether
 * it has loaded.
 */
export const useCatalog = () => {
  const { data, isPending } = useAllItems();
  const itemsById = useMemo(
    () => new Map<string, Item>((data ?? []).map((item) => [item.id, item])),
    [data],
  );
  const itemsOf = useCallback(
    (group: DeclutteringGroup): Item[] | null =>
      isPending ? null : group.itemIds.flatMap((id) => itemsById.get(id) ?? []),
    [isPending, itemsById],
  );
  return { itemsById, itemsOf, loaded: !isPending };
};

/**
 * Whether a session's group is this group of the analysis. A session keeps a copy of its group,
 * so the match is by the title and the items.
 */
export const isSameGroup = (a: DeclutteringGroup, b: DeclutteringGroup): boolean =>
  a.title === b.title &&
  a.itemIds.length === b.itemIds.length &&
  a.itemIds.every((id) => b.itemIds.includes(id));
