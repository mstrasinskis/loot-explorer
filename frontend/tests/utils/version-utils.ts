import type { Page } from '@playwright/test';
import type { components } from '../../src/api/schema.gen';

type HealthResponse = components['schemas']['HealthResponse'];

/** A made-up version with its source, as the health check gives them. */
export const HEALTH: HealthResponse = {
  status: 'ok',
  version: '0.4.2',
  sourceUrl: 'https://example.com/loot-explorer/tree/v0.4.2',
};

/**
 * Answer the health check, which Settings reads for the version and the source, with `health`.
 * A spec that opens Settings needs it: unmocked, the read goes through the dev server's proxy to
 * whatever runs on :8000.
 */
export const mockVersion = async (page: Page, health: HealthResponse = HEALTH): Promise<void> => {
  await page.route('**/api/health', (route) => route.fulfill({ json: health }));
};
