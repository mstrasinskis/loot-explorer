import { expect, test, type Page } from '@playwright/test';
import { DEFAULT_ITEM_SIZE } from '../src/itemSize';
import { putStoredItem, waitForSaccusDbStores } from './utils/db-utils';

const createStoredNavigationItem = async (
  page: Page,
  id: string,
  name: string,
  creationTime: number,
): Promise<void> => {
  await putStoredItem(page, {
    id,
    creationTime,
    lastEditedTime: creationTime,
    name,
    owner: 'me',
    description: 'Used to verify item detail navigation',
    size: DEFAULT_ITEM_SIZE,
    tags: ['navigation'],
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
      description: 'Used to verify item detail navigation',
      size: DEFAULT_ITEM_SIZE,
      tags: ['navigation'],
      color: 'blue',
      material: 'cotton',
      weight: 0.8,
    },
  });
};

test.describe('item detail navigation', () => {
  test('moves between items with transition direction state', async ({ page }) => {
    const now = Date.now();
    const firstItem = {
      id: `nav-first-${now}`,
      name: `Navigation First ${now}`,
    };
    const secondItem = {
      id: `nav-second-${now}`,
      name: `Navigation Second ${now}`,
    };

    await page.goto('/');
    await waitForSaccusDbStores(page);
    await createStoredNavigationItem(page, firstItem.id, firstItem.name, now);
    await createStoredNavigationItem(page, secondItem.id, secondItem.name, now + 1);

    await page.goto(`/item/${firstItem.id}`);
    await expect(page.getByTestId('item-detail-name')).toHaveText(firstItem.name);

    await page.getByTestId('item-detail-next-button').click();

    await expect(page).toHaveURL(new RegExp(`/item/${secondItem.id}$`));
    await expect(page.getByTestId('item-detail-name')).toHaveText(secondItem.name);
    await expect(page.locator(':root')).toHaveAttribute('data-item-nav-direction', 'next');

    await page.keyboard.press('ArrowLeft');

    await expect(page).toHaveURL(new RegExp(`/item/${firstItem.id}$`));
    await expect(page.getByTestId('item-detail-name')).toHaveText(firstItem.name);
    await expect(page.locator(':root')).toHaveAttribute('data-item-nav-direction', 'prev');
  });
});
