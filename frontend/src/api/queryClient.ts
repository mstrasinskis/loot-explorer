import { QueryClient } from '@tanstack/react-query';

// A module-level client, so that code outside React, such as a 401 handler, can clear the cache.
export const queryClient = new QueryClient();
