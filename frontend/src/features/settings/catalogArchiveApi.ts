import { useMutation, useQueryClient } from '@tanstack/react-query';
import { apiRequest } from '../../api/client';
import { type ErrorCode, userMessage } from '../../api/errors';
import type { components } from '../../api/schema.gen';
import { invalidateItems } from '../../item/itemQueries';
import { MAX_PROFILE_NOTES } from '../../item/note';
import { ACCOUNT_QUERY_KEY } from '../auth/accountApi';
import { invalidateProfile } from './profileApi';
import { USAGE_QUERY_KEY } from './usageApi';

export type CatalogImport = components['schemas']['CatalogImport'];

const IMPORT_FAILED_MESSAGE = 'The file could not be imported. Please try again.';
const NOT_A_CATALOG_MESSAGE =
  "This file isn't a catalog that Loot Explorer exported, or it is damaged. Nothing was imported.";
const TOO_LARGE_MESSAGE = 'This file is larger than this server imports. Nothing was imported.';

// The codes with a text of their own. The others get IMPORT_FAILED_MESSAGE.
const IMPORT_MESSAGES: Partial<Record<ErrorCode, string>> = {
  not_an_archive: NOT_A_CATALOG_MESSAGE,
  missing_catalog: NOT_A_CATALOG_MESSAGE,
  invalid_catalog:
    'The catalog in this file has things or notes that Loot Explorer refuses. Nothing was imported.',
  unsupported_catalog_version:
    'This file comes from a version of Loot Explorer that this one cannot read. Nothing was imported.',
  archive_too_large: TOO_LARGE_MESSAGE,
  request_too_large: TOO_LARGE_MESSAGE,
  too_many_notes: `With yours, the file's notes about you would be more than ${MAX_PROFILE_NOTES}. Remove some of yours, then import again. Nothing was imported.`,
};

/**
 * The address of the catalog as a ZIP file: the things with their notes, functions and photos, and
 * the notes about the person. A link to it with `download` has the browser save it to the disk as
 * it streams, under the day's date that the server names it by, with the sign-in's cookie.
 */
export const CATALOG_EXPORT_URL = '/api/catalog/export';

export type CatalogImportRequest = {
  file: File;
  /** Whether the file's things and notes about the person take the place of the catalog's */
  replace: boolean;
};

/**
 * Add the things of an exported catalog to this one, each as a new thing, or with `replace` put
 * them in place of this one's things and notes about the person.
 */
const importCatalog = async ({ file, replace }: CatalogImportRequest): Promise<CatalogImport> => {
  const path = replace ? '/api/catalog/import?replace=true' : '/api/catalog/import';
  try {
    return await apiRequest<CatalogImport>(path, { method: 'POST', body: file });
  } catch (error) {
    throw new Error(userMessage(error, IMPORT_FAILED_MESSAGE, IMPORT_MESSAGES));
  }
};

export const useImportCatalog = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: importCatalog,
    // After a failure too: the embeddings of a failed request may have been billed.
    onSettled: () => {
      void invalidateItems(queryClient);
      void invalidateProfile(queryClient);
      void queryClient.invalidateQueries({ queryKey: ACCOUNT_QUERY_KEY });
      void queryClient.invalidateQueries({ queryKey: USAGE_QUERY_KEY });
    },
  });
};
