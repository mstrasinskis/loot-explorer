import { useQuery } from '@tanstack/react-query';
import { apiRequest } from '../../api/client';
import type { components } from '../../api/schema.gen';

export type HealthResponse = components['schemas']['HealthResponse'];

/**
 * The server's version and the address of its source, from the health check, which needs no
 * sign-in, so none is sent.
 */
export const useAppVersion = () =>
  useQuery({
    queryKey: ['version'],
    queryFn: () => apiRequest<HealthResponse>('/api/health', { withoutSignIn: true }),
  });
