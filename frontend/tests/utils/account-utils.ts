import { randomBytes } from 'node:crypto';
import type { Page } from '@playwright/test';

/** A new sign-in's secret in the backend's format. Tests make their secrets at run time. */
export const makeSignInSecret = (): string => `loot_${randomBytes(16).toString('hex')}`;

/**
 * Store `secret` as this device's sign-in before every page load, keeping what else the app
 * stored, such as the theme.
 */
export const storeSignIn = async (page: Page, secret: string): Promise<void> => {
  await page.addInitScript((value) => {
    // What zustand's persist middleware stores for `useUserStore` in src/store.ts.
    const stored = JSON.parse(localStorage.getItem('user-storage') ?? 'null');
    localStorage.setItem(
      'user-storage',
      JSON.stringify({ state: { ...stored?.state, signInSecret: value }, version: 16 }),
    );
  }, secret);
};
