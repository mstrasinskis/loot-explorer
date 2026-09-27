export const NO_STORED_IN_CONTAINER = '';

export const normalizeStoredIn = (value: unknown): string =>
  typeof value === 'string' ? value.trim() : NO_STORED_IN_CONTAINER;

export const normalizeIsContainer = (value: unknown): boolean => value === true;
