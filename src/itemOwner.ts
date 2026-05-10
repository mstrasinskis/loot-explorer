export const normalizeItemOwner = (owner: unknown): string => {
  const normalizedOwner = typeof owner === 'string' ? owner.trim() : '';
  return normalizedOwner.toLowerCase() === 'me' ? '' : normalizedOwner;
};

export const isItemOwnerMe = (owner: unknown): boolean => normalizeItemOwner(owner) === '';

export const getStoredItemOwner = (owner: unknown): string => normalizeItemOwner(owner);

export const getDetectedItemOwner = (owner: unknown): string => normalizeItemOwner(owner) || 'me';
