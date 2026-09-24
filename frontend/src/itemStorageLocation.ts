import type { Item } from './itemTypes';

export const NO_STORED_IN_CONTAINER = '';

export type ItemContainerOption = {
  id: string;
  name: string;
};

export const normalizeStoredIn = (value: unknown): string =>
  typeof value === 'string' ? value.trim() : NO_STORED_IN_CONTAINER;

export const normalizeIsContainer = (value: unknown): boolean => value === true;

/**
 * A container is still a normal item; `isContainer` only makes it selectable as
 * a storage location. `storedIn` keeps the container item UUID so item renames
 * do not break the relationship.
 */
export const createContainerOptions = (
  items: Item[],
  currentItemId?: string | null,
): ItemContainerOption[] => {
  return items
    .filter((item) => normalizeIsContainer(item.isContainer) && item.id !== currentItemId)
    .map((item) => ({ id: item.id, name: item.name }))
    .sort((left, right) => left.name.localeCompare(right.name));
};
