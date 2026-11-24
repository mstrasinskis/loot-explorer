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
    // Every request is sent, whatever the browser says of its network. The library's default holds
    // a request back while `navigator.onLine` is false, with no error and no end, and a server on
    // this machine or this network answers without the internet anyway. A request that cannot
    // leave fails as an unreachable server, with its retry.
    queries: {
      networkMode: 'always',
      retry: (failureCount, error) => failureCount < MAX_RETRIES && isRetryable(error),
      // The default of that mode is off. On, a failed load reads again once the network is back.
      refetchOnReconnect: true,
    },
    mutations: { networkMode: 'always' },
  },
});
