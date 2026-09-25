import { apiRequest } from './client';
import type { components } from './schema.gen';

export type CatalogQuery = components['schemas']['CatalogQuery'];
export type SearchResponse = components['schemas']['SearchResponse'];
export type UnsavedItem = components['schemas']['UnsavedItem'];
type DuplicatesResponse = components['schemas']['DuplicatesResponse'];

// The limit of `SearchRequest.query` in the contract.
export const MAX_SEARCH_QUERY_LENGTH = 500;

/** Search the catalog. Each search makes two billed model calls. */
export const searchItems = (query: string): Promise<SearchResponse> =>
  apiRequest<SearchResponse>('/api/search', { method: 'POST', json: { query } });

/** The IDs of the stored items that each unsaved item may duplicate, best first, by its key. */
export const findDuplicates = async (items: UnsavedItem[]): Promise<Map<string, string[]>> => {
  const { results } = await apiRequest<DuplicatesResponse>('/api/items/duplicates', {
    method: 'POST',
    json: { items },
  });
  return new Map(results.map(({ key, candidates }) => [key, candidates]));
};
