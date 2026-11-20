import { expect, type Page, test } from '@playwright/test';
import type { components } from '../src/api/schema.gen';
import { mockEmptyConversation } from './utils/assistant-utils';
import { makeSignInSecret, storeSignIn } from './utils/account-utils';
import { mockNoTrials } from './utils/trial-utils';

type ItemListResponse = components['schemas']['ItemListResponse'];

/** The browser's colour for its own frame: the first theme-color meta whose media matches. */
const themeColor = (page: Page) =>
  page.evaluate(
    () =>
      [...document.querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]')].find(
        (meta) => matchMedia(meta.media).matches,
      )?.content,
  );

test.beforeEach(async ({ page }) => {
  // The chat on the home page reads the catalog for the thumbnails of the cited items.
  const catalog: ItemListResponse = { items: [] };
  await page.route('**/api/items', (route) => route.fulfill({ json: catalog }));
  await mockNoTrials(page);
  await mockEmptyConversation(page);
  await storeSignIn(page, makeSignInSecret());
});

test('follows the system scheme in Auto', async ({ page }) => {
  const root = page.locator('html');
  await page.emulateMedia({ colorScheme: 'dark' });
  await page.goto('/');
  await expect(page.getByTestId('assistant-input')).toBeVisible();
  await expect(root).toContainClass('dark');
  expect(await themeColor(page)).toBe('#17171A');

  await page.emulateMedia({ colorScheme: 'light' });

  await expect(root).not.toContainClass('dark');
  await expect(root).toHaveCSS('color-scheme', 'light');
  expect(await themeColor(page)).toBe('#FCFCFD');
});

test('keeps a chosen theme over the system scheme from the start of a reload', async ({ page }) => {
  const root = page.locator('html');
  await page.emulateMedia({ colorScheme: 'dark' });
  await page.goto('/');
  await page.getByTestId('app-menu-button').click();
  await page.getByTestId('theme-mode-light').click();

  // The menu stays open, with the choice checked.
  await expect(page.getByTestId('theme-mode-light')).toHaveAttribute('aria-checked', 'true');
  await expect(page.getByTestId('theme-mode-auto')).toHaveAttribute('aria-checked', 'false');
  await expect(root).not.toContainClass('dark');
  expect(await themeColor(page)).toBe('#FCFCFD');

  // Without the app, public/theme.js applies the choice alone, so it reads it where the store
  // keeps it.
  await page.route('**/src/main.tsx', (route) => route.abort());
  await page.reload();

  await expect(root).not.toContainClass('dark');
  await expect(root).toHaveCSS('color-scheme', 'light');
  expect(await themeColor(page)).toBe('#FCFCFD');
});

test('chooses a theme from the keyboard', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'light' });
  await page.goto('/');
  await page.getByTestId('app-menu-button').focus();
  await page.keyboard.press('Enter');
  // The menu opens on Your things, and the arrows go past Declutter, Before you buy and Clear chat
  // through the segments. Radix moves the focus after a timeout, so each press waits for the one
  // before it.
  await expect(page.getByTestId('catalog-link')).toBeFocused();
  for (const testId of [
    'decluttering-link',
    'before-you-buy-menu-item',
    'clear-chat-menu-item',
    'theme-mode-auto',
    'theme-mode-light',
    'theme-mode-dark',
  ]) {
    await page.keyboard.press('ArrowDown');
    await expect(page.getByTestId(testId)).toBeFocused();
  }
  await page.keyboard.press('Enter');

  await expect(page.locator('html')).toContainClass('dark');
  await expect(page.getByTestId('theme-mode-dark')).toHaveAttribute('aria-checked', 'true');
});
