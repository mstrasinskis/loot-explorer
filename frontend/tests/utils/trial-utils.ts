import type { Page } from '@playwright/test';
import type { components } from '../../src/api/schema.gen';

type TrialList = components['schemas']['TrialList'];

/**
 * Answer the read of the active trials, which the home page shows above the chat, with none.
 * Unmocked, the read goes through the dev server's proxy to a backend running on :8000, whose 401
 * to the test's sign-in brings back the start screen.
 */
export const mockNoTrials = async (page: Page): Promise<void> => {
  const trials: TrialList = { trials: [] };
  await page.route('**/api/decluttering/trials', (route) => route.fulfill({ json: trials }));
};
