import { expect, test } from '@playwright/test';
import { createItemManually } from './utils/item-utils';

test.describe('settings editing flow', () => {
  test('shows indexedDB statistics section', async ({ page }) => {
    await page.goto('/');
    await page.getByTestId('settings-link').click();
    await expect(page).toHaveURL(/\/settings$/);

    await expect(page.getByTestId('settings-db-usage-bar')).toBeVisible();
    await expect(page.getByTestId('settings-db-usage-bar')).toHaveAttribute('title', /IndexedDB usage:/);
    await expect(page.getByTestId('settings-db-used-size')).toBeVisible();
    await expect(page.getByTestId('settings-db-used-size')).toContainText('/');
  });

  test('updates settings and persists edited values', async ({ page }) => {
    const updatedLanguage = 'lv';
    const updatedSecretKey = `gemini-test-key-${Date.now()}`;

    await page.goto('/');
    await expect(page.getByTestId('home-language-display')).toContainText('Language: en');

    await page.getByTestId('settings-link').click();
    await expect(page).toHaveURL(/\/settings$/);
    await expect(page.getByTestId('settings-form')).toBeVisible();

    await page.getByTestId('settings-language-select').selectOption(updatedLanguage);
    await page.getByTestId('settings-secret-key-input').fill(updatedSecretKey);

    page.once('dialog', dialog => {
      expect(dialog.message()).toBe('Settings saved!');
      dialog.accept();
    });

    await page.getByTestId('settings-save-button').click();

    await page.getByTestId('settings-back-home-link').click();
    await expect(page).toHaveURL('/');
    await expect(page.getByTestId('home-language-display')).toContainText(`Language: ${updatedLanguage}`);

    await page.getByTestId('settings-link').click();
    await expect(page.getByTestId('settings-language-select')).toHaveValue(updatedLanguage);
    await expect(page.getByTestId('settings-secret-key-input')).toHaveValue(updatedSecretKey);
  });

  test('does not preserve unsaved setting changes when user cancels', async ({ page }) => {
    const unsavedLanguage = 'ru';
    const unsavedSecretKey = `unsaved-test-key-${Date.now()}`;

    await page.goto('/');
    await expect(page.getByTestId('home-language-display')).toContainText('Language: en');

    await page.getByTestId('settings-link').click();
    await expect(page).toHaveURL(/\/settings$/);
    await expect(page.getByTestId('settings-form')).toBeVisible();

    await page.getByTestId('settings-language-select').selectOption(unsavedLanguage);
    await page.getByTestId('settings-secret-key-input').fill(unsavedSecretKey);

    await page.getByTestId('settings-back-home-link').click();
    await expect(page).toHaveURL('/');
    await expect(page.getByTestId('home-language-display')).toContainText('Language: en');

    await page.getByTestId('settings-link').click();
    await expect(page.getByTestId('settings-language-select')).toHaveValue('en');
    await expect(page.getByTestId('settings-secret-key-input')).toHaveValue('');
  });

  test('duplicates and clears items via dev tools', async ({ page }) => {
    const itemName = `DevTools Item ${Date.now()}`;

    await createItemManually(page, {
      name: itemName,
      tags: 'dev,tools',
      color: 'black',
      material: 'synthetic',
      purchaseDate: '2026-01-01',
      purchasePrice: '10',
      weight: '1',
    });

    await expect(page.getByTestId(/item-name-/).filter({ hasText: itemName })).toHaveCount(1);

    await page.getByTestId('settings-link').click();
    await expect(page).toHaveURL(/\/settings$/);
    await expect(page.getByTestId('settings-dev-tools-section')).toBeVisible();

    await page.getByTestId('settings-duplicate-count-input').fill('2');
    await page.getByTestId('settings-duplicate-items-button').click();
    await expect(page.getByTestId('settings-dev-status')).toContainText('Added 2 item(s)');

    await page.getByTestId('settings-back-home-link').click();
    await expect(page).toHaveURL('/');
    await expect(page.getByTestId(/item-name-/).filter({ hasText: itemName })).toHaveCount(3);

    await page.getByTestId('settings-link').click();
    await expect(page).toHaveURL(/\/settings$/);
    await page.getByTestId('settings-clear-items-button').click();
    await expect(page.getByTestId('settings-dev-status')).toContainText('Cleared all items.');

    await page.getByTestId('settings-back-home-link').click();
    await expect(page).toHaveURL('/');
    await expect(page.getByTestId('empty-state')).toBeVisible();
    await expect(page.getByTestId(/item-name-/).filter({ hasText: itemName })).toHaveCount(0);
  });
});
