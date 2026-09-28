import { randomBytes } from 'node:crypto';
import type { Page } from '@playwright/test';

/** A new token in the backend's format. Tests make their tokens at run time. */
export const makeToken = (): string => `saccus_${randomBytes(16).toString('hex')}`;

/** Store `token` as the app's account token before every page load. */
export const storeAccountToken = async (page: Page, token: string): Promise<void> => {
  await page.addInitScript((value) => {
    // What zustand's persist middleware stores for `useUserStore` in src/store.ts.
    localStorage.setItem(
      'user-storage',
      JSON.stringify({ state: { accountToken: value }, version: 11 }),
    );
  }, token);
};
