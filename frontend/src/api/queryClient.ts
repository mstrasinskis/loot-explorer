import { QueryClient } from '@tanstack/react-query';
import { ApiRequestError, ServerUnreachableError } from './errors';

const MAX_RETRIES = 3;

// A 4xx answer stays the same on a retry.
const isRetryable = (error: Error): boolean =>
  error instanceof ServerUnreachableError ||
  (error instanceof ApiRequestError && error.status >= 500);

// A module-level client, so that code outside React, such as a 401 handler, can clear the cache.
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: (failureCount, error) => failureCount < MAX_RETRIES && isRetryable(error),
    },
  },
});
