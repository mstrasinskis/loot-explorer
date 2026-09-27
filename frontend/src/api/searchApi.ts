import { apiRequest } from './client';
import type { components } from './schema.gen';

export type UnsavedItem = components['schemas']['UnsavedItem'];
type DuplicatesResponse = components['schemas']['DuplicatesResponse'];

/** The IDs of the stored items that each unsaved item may duplicate, best first, by its key. */
export const findDuplicates = async (items: UnsavedItem[]): Promise<Map<string, string[]>> => {
  const { results } = await apiRequest<DuplicatesResponse>('/api/items/duplicates', {
    method: 'POST',
    json: { items },
  });
  return new Map(results.map(({ key, candidates }) => [key, candidates]));
};
