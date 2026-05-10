import { expect, test, type Page } from '@playwright/test';
import { createItemManually } from './utils/item-utils';
import { DEFAULT_ITEM_SIZE } from '../src/itemSize';
import { putStoredItem, waitForSaccusDbStores } from './utils/db-utils';

const createStoredHomeItem = async (
  page: Page,
  options: { id: string; name: string; isPresent: boolean },
) => {
  const now = Date.now();

  await waitForSaccusDbStores(page);
  await putStoredItem(page, {
    id: options.id,
    creationTime: now,
    lastEditedTime: now,
    name: options.name,
    owner: 'me',
    description: 'Stored item for home view mode assertions',
    size: DEFAULT_ITEM_SIZE,
    tags: ['home', 'table'],
    color: 'blue',
    material: 'cotton',
    purchaseDate: new Date('2026-04-17T00:00:00').getTime(),
    purchaseDateInput: 'date',
    purchasePrice: options.isPresent ? 0 : 55,
    annualUpkeep: 0,
    annualUsageFrequency: 1,
    storedIn: '',
    isContainer: false,
    isPresent: options.isPresent,
    weight: 0.8,
    detected: {
      name: options.name,
      owner: 'me',
      description: 'Stored item for home view mode assertions',
      size: DEFAULT_ITEM_SIZE,
      tags: ['home', 'table'],
      color: 'blue',
      material: 'cotton',
      weight: 0.8,
    },
  });
};

test.describe('home item view mode', () => {
  test.skip('renders compact home cards when compact view is toggled on', async ({ page }) => {
    const itemName = `Compact View Item ${Date.now()}`;

    await createItemManually(page, {
      name: itemName,
      size: DEFAULT_ITEM_SIZE,
      tags: 'compact,view',
      color: 'black',
      material: 'metal',
      purchaseDate: '2026-04-17',
      purchasePrice: '42',
      weight: '1.1',
      description: 'This description should be hidden in compact mode.',
    });

    const viewToggle = page.getByTestId('home-view-mode-toggle');
    await expect(viewToggle).toHaveAttribute('data-home-view-mode', 'standard');

    await viewToggle.click();

    await expect(viewToggle).toHaveAttribute('data-home-view-mode', 'compact');
    await expect(page.getByTestId('home-item-list')).toHaveAttribute(
      'data-home-view-mode',
      'compact',
    );
    await expect(page.getByTestId(/item-name-/).filter({ hasText: itemName })).toHaveCount(1);
    await expect(page.getByTestId(/item-color-/)).toHaveCount(0);
    await expect(page.getByTestId(/item-present-badge-/)).toHaveCount(0);
    await expect(page.locator('[data-test-id^="item-description-"]')).toHaveCount(0);
    await expect(page.locator('[data-test-id^="item-size-"]')).toHaveCount(0);
    await expect(page.locator('[data-test-id^="item-weight-"]')).toHaveCount(0);
    await expect(page.locator('[data-test-id^="item-price-"]')).toHaveCount(0);
    await expect(page.locator('[data-test-id^="item-monthly-cost-"]')).toHaveCount(0);
    await expect(page.locator('[data-test-id^="item-cost-per-use-"]')).toHaveCount(0);
  });

  test('persists toggled home item view mode across reloads and can switch back', async ({
    page,
  }) => {
    const itemName = `Standard View Item ${Date.now()}`;

    await createItemManually(page, {
      name: itemName,
      size: DEFAULT_ITEM_SIZE,
      tags: 'standard,view',
      color: 'blue',
      material: 'synthetic',
      purchaseDate: '2026-04-17',
      purchasePrice: '55',
      weight: '0.8',
      description: 'This description is visible only in standard view.',
    });

    const viewToggle = page.getByTestId('home-view-mode-toggle');

    await viewToggle.click();
    await expect(viewToggle).toHaveAttribute('data-home-view-mode', 'compact');

    await page.reload();
    await expect(viewToggle).toHaveAttribute('data-home-view-mode', 'compact');
    await expect(page.getByTestId('home-item-list')).toHaveAttribute(
      'data-home-view-mode',
      'compact',
    );
    await expect(page.locator('[data-test-id^="item-description-"]')).toHaveCount(0);

    await viewToggle.click();
    await expect(viewToggle).toHaveAttribute('data-home-view-mode', 'standard');
    await expect(page.getByTestId('home-item-list')).toHaveAttribute(
      'data-home-view-mode',
      'standard',
    );
    await expect(page.getByTestId(/item-name-/).filter({ hasText: itemName })).toHaveCount(1);
    await expect(page.locator('[data-test-id^="item-description-"]')).toHaveCount(1);
    await expect(page.locator('[data-test-id^="item-size-"]')).toHaveCount(1);
    await expect(page.locator('[data-test-id^="item-weight-"]')).toHaveCount(1);
    await expect(page.locator('[data-test-id^="item-price-"]')).toHaveCount(1);
    await expect(page.locator('[data-test-id^="item-monthly-cost-"]')).toHaveCount(1);
    await expect(page.locator('[data-test-id^="item-cost-per-use-"]')).toHaveCount(1);
  });

  test('renders only the gift icon for present item prices in table view', async ({ page }) => {
    const itemId = `present-table-${Date.now()}`;
    const itemName = `Present Table Item ${Date.now()}`;

    await page.goto('/');
    await createStoredHomeItem(page, { id: itemId, name: itemName, isPresent: true });
    await page.reload();

    await page.getByRole('radio', { name: 'Table view' }).click();

    const priceCell = page.getByTestId(`item-table-price-${itemId}`);
    await expect(page.getByTestId(`item-table-row-${itemId}`)).toBeVisible();
    await expect(priceCell).toBeVisible();
    await expect(priceCell).toHaveAccessibleName('Present');
    await expect(priceCell).toHaveText('');
  });
});
