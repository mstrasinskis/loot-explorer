import { useQuery } from '@tanstack/react-query';
import { apiRequest } from '../../api/client';
import type { components } from '../../api/schema.gen';

export type HealthResponse = components['schemas']['HealthResponse'];

const healthQuery = {
  queryKey: ['version'],
  queryFn: () => apiRequest<HealthResponse>('/api/health', { withoutSignIn: true }),
};

/**
 * The server's version and the address of its source, from the health check, which needs no
 * sign-in, so none is sent.
 */
export const useAppVersion = () => useQuery(healthQuery);

/**
 * Whether the instance blurs the background of a photo, from the same health check: false while
 * it loads, after a failure, and on an instance whose setting is off, so no button shows then
 * (docs/adr/0044-background-blur-by-a-model-in-the-image.md). It holds until the page loads again.
 */
export const useBackgroundBlurOffered = (): boolean =>
  useQuery({ ...healthQuery, staleTime: Infinity, select: (health) => health.backgroundBlur })
    .data === true;
