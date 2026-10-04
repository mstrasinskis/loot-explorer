import { useQuery } from '@tanstack/react-query';
import { apiRequest } from '../../api/client';
import type { components } from '../../api/schema.gen';

export type UsageResponse = components['schemas']['UsageResponse'];

/** The usage that the server recorded for the account's billed requests. */
export const useUsage = () =>
  useQuery({ queryKey: ['usage'], queryFn: () => apiRequest<UsageResponse>('/api/usage') });
