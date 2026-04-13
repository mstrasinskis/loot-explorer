import { expect, test } from '@playwright/test';

const itemName = 'Manual Flow Jacket';

test.describe('manual add flows', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/');
  });

  test('lets the user cancel manual add without creating an item', async ({ page }) => {
    await expect(page.getByTestId('add-manually-link')).toBeVisible();

    await page.getByTestId('add-manually-link').click();

    await expect(page).toHaveURL(/\/add-item$/);
    await expect(page.getByTestId('add-item-form')).toBeVisible();

    await page.getByTestId('item-name-input').fill(itemName);
    await page.getByTestId('cancel-add-item-button').click();

    await expect(page).toHaveURL('/');
    await expect(page.getByTestId('empty-state')).toBeVisible();
    await expect(page.getByTestId(/item-name-/).filter({ hasText: itemName })).toHaveCount(0);
  });

  test('lets the user manually add an item from the form', async ({ page }) => {
    await page.getByTestId('add-manually-link').click();

    await expect(page).toHaveURL(/\/add-item$/);
    await expect(page.getByTestId('add-item-form-container')).toBeVisible();

    await page.getByTestId('item-name-input').fill(itemName);
    await page.getByTestId('item-tags-input').fill('outerwear, winter, travel');
    await page.getByTestId('item-color-input').fill('navy');
    await page.getByTestId('item-material-select').selectOption('cotton');
    await page.getByTestId('item-purchase-date-input').fill('2026-01-15');
    await page.getByTestId('item-price-input').fill('89.50');
    await page.getByTestId('item-weight-input').fill('1.25');

    await page.getByTestId('save-item-button').click();

    await expect(page).toHaveURL('/');
    await expect(page.getByTestId(/item-name-/).filter({ hasText: itemName })).toHaveCount(1);
    await expect(page.getByTestId(/item-color-/).filter({ hasText: 'navy' })).toHaveCount(1);
    await expect(page.getByTestId(/item-price-/).filter({ hasText: '€89.50' })).toHaveCount(1);
    await expect(page.getByTestId(/item-weight-/).filter({ hasText: '1.25 kg' })).toHaveCount(1);
  });
});
