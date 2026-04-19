import { expect, test } from '@playwright/test';
import { createItemManually, ItemInput } from './utils/item-utils';
import { DEFAULT_ITEM_SIZE } from '../src/itemSize';
import { getTodayDateInputValue } from '../src/utils/dateInputUtils';

const manualItem: ItemInput = {
  name: 'Manual Flow Jacket',
  size: DEFAULT_ITEM_SIZE,
  tags: 'outerwear, winter, travel',
  color: 'navy',
  material: 'cotton',
  purchaseDate: '2026-01-15',
  purchasePrice: '89.50',
  weight: '1.25',
};

test.describe('manual add flows', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/');
  });

  test('lets the user cancel manual add without creating an item', async ({ page }) => {
    await expect(page.getByTestId('add-manually-link')).toBeVisible();

    await page.getByTestId('add-manually-link').click();

    await expect(page).toHaveURL(/\/add-item$/);
    await expect(page.getByTestId('add-item-form')).toBeVisible();

    await page.getByTestId('item-name-input').fill(manualItem.name);
    await page.getByTestId('cancel-add-item-button').click();

    await expect(page).toHaveURL('/');
    await expect(page.getByTestId('empty-state')).toBeVisible();
    await expect(page.getByTestId(/item-name-/).filter({ hasText: manualItem.name })).toHaveCount(0);
  });

  test('lets the user manually add an item from the form', async ({ page }) => {
    await page.getByTestId('add-manually-link').click();
    await expect(page.getByTestId('item-purchase-date-input')).toHaveAttribute('max', getTodayDateInputValue());
    await page.goto('/');

    await createItemManually(page, manualItem);
  });

  test('lets the user manually add a present item', async ({ page }) => {
    const presentItem: ItemInput = {
      ...manualItem,
      name: `Present Flow Jacket ${Date.now()}`,
      purchasePrice: '125.00',
      isPresent: true,
    };

    const itemId = await createItemManually(page, presentItem);

    await expect(page.getByTestId(`item-present-badge-${itemId}`)).toBeVisible();
    await page.getByTestId(`item-card-${itemId}`).click();

    await expect(page.getByTestId('item-detail-present-badge')).toBeVisible();
    await expect(page.getByTestId('item-detail-price')).toHaveText('Present');
    await expect(page.getByTestId('item-detail-monthly-cost')).toHaveText('$0.00/mo');
  });
});
