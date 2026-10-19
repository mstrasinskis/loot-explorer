import { useMutation, useQueryClient } from '@tanstack/react-query';
import { apiRequestEvents } from '../../api/client';
import { type ErrorCode, userMessage } from '../../api/errors';
import type { components } from '../../api/schema.gen';
import { invalidateItems } from '../../item/itemQueries';
import { USAGE_QUERY_KEY } from './usageApi';

export type FunctionsRefreshItem = components['schemas']['FunctionsRefreshItemEvent'];
export type FunctionsRefreshDone = components['schemas']['FunctionsRefreshDoneEvent'];
type FunctionsRefreshEvent =
  | FunctionsRefreshItem
  | FunctionsRefreshDone
  | components['schemas']['FunctionsRefreshErrorEvent'];

const UNAVAILABLE_MESSAGE = 'The functions could not be refreshed right now. Try again later.';
const STOPPED_MESSAGE =
  'The refresh stopped at a thing the model could not read. Run it again to go on from there.';

// The codes with a text of their own. The others get UNAVAILABLE_MESSAGE.
const ERROR_MESSAGES: Partial<Record<ErrorCode, string>> = {
  invalid_model_output: STOPPED_MESSAGE,
  sensitive_content: STOPPED_MESSAGE,
  provider_timeout:
    'The model took too long to answer. Run the refresh again to go on from where it stopped.',
};

/**
 * Refresh the functions of every thing, calling `onItem` with each thing once it is done, and
 * return the run's totals. The things before a failure keep their new functions, and the next
 * run goes on from them.
 */
const refreshFunctions = async (
  onItem: (item: FunctionsRefreshItem) => void,
): Promise<FunctionsRefreshDone> => {
  try {
    return await apiRequestEvents<FunctionsRefreshEvent, 'done'>('/api/functions/refresh', {
      method: 'POST',
      last: 'done',
      onEvent: onItem,
    });
  } catch (error) {
    throw new Error(userMessage(error, UNAVAILABLE_MESSAGE, ERROR_MESSAGES));
  }
};

export const useRefreshFunctions = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: refreshFunctions,
    // After a failure too: the things before it have new functions, and every call counts.
    onSettled: () => {
      void invalidateItems(queryClient);
      void queryClient.invalidateQueries({ queryKey: USAGE_QUERY_KEY });
    },
  });
};
