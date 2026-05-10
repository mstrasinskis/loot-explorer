import { expect, test, type Page } from '@playwright/test';
import { DEFAULT_ITEM_SIZE } from '../src/itemSize';
import { putStoredItem, waitForSaccusDbStores } from './utils/db-utils';

const createStoredDetailItem = async (page: Page, name: string): Promise<void> => {
  const now = Date.now();

  await page.goto('/');
  await waitForSaccusDbStores(page);
  await putStoredItem(page, {
    id: `item-${now}`,
    creationTime: now,
    lastEditedTime: now,
    name,
    owner: 'me',
    description: 'Used to verify item detail back navigation',
    size: DEFAULT_ITEM_SIZE,
    tags: ['travel', 'back'],
    color: 'blue',
    material: 'cotton',
    purchaseDate: new Date('2026-02-14T00:00:00').getTime(),
    purchaseDateInput: 'date',
    purchasePrice: 64.9,
    annualUpkeep: 0,
    annualUsageFrequency: 1,
    storedIn: '',
    isContainer: false,
    isPresent: false,
    weight: 0.8,
    detected: {
      name,
      owner: 'me',
      description: 'Used to verify item detail back navigation',
      size: DEFAULT_ITEM_SIZE,
      tags: ['travel', 'back'],
      color: 'blue',
      material: 'cotton',
      weight: 0.8,
    },
  });

  await page.goto(`/item/item-${now}`);
};

test.describe('escape back navigation', () => {
  test('returns home from the item detail page when Escape is pressed', async ({ page }) => {
    const itemName = `Escape Detail Item ${Date.now()}`;

    await createStoredDetailItem(page, itemName);
    await expect(page.getByTestId('item-detail-page')).toBeVisible();

    await page.keyboard.press('Escape');

    await expect(page).toHaveURL('/');
    await expect(page.getByTestId(/item-name-/).filter({ hasText: itemName })).toHaveCount(1);
  });

  test('returns home from the item detail page when the back button is clicked', async ({
    page,
  }) => {
    const itemName = `Back Button Detail Item ${Date.now()}`;

    await createStoredDetailItem(page, itemName);
    await expect(page.getByTestId('item-detail-page')).toBeVisible();

    await page.getByTestId('item-detail-back-home-link').click();

    await expect(page).toHaveURL('/');
    await expect(page.getByTestId(/item-name-/).filter({ hasText: itemName })).toHaveCount(1);
  });

  test('returns home from the add-item page when Escape is pressed outside form fields', async ({
    page,
  }) => {
    await page.goto('/add-item');
    await expect(page.getByTestId('add-item-form')).toBeVisible();

    await page.keyboard.press('Escape');

    await expect(page).toHaveURL('/');
    await expect(page.getByTestId('home-main-block')).toBeVisible();
  });

  test('does not navigate away when Escape is pressed inside an add-item input', async ({
    page,
  }) => {
    await page.goto('/add-item');

    const nameInput = page.getByTestId('item-name-input');

    await nameInput.fill('Escape Guard Item');
    await page.keyboard.press('Escape');

    await expect(page).toHaveURL(/\/add-item$/);
    await expect(nameInput).toHaveValue('Escape Guard Item');
  });
});
