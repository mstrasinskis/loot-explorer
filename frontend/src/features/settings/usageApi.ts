import { useQuery } from '@tanstack/react-query';
import { apiRequest } from '../../api/client';
import type { components } from '../../api/schema.gen';

export type UsageResponse = components['schemas']['UsageResponse'];
export type UsageTotals = components['schemas']['UsageTotals'];

// A billed run elsewhere in Settings invalidates it.
export const USAGE_QUERY_KEY = ['usage'] as const;

/** The usage that the server recorded for the account's billed requests. */
export const useUsage = () =>
  useQuery({ queryKey: USAGE_QUERY_KEY, queryFn: () => apiRequest<UsageResponse>('/api/usage') });
