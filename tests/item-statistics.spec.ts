import { expect, test } from '@playwright/test';
import { createItemManually } from './utils/item-utils';
import { DEFAULT_ITEM_SIZE } from '../src/itemSize';

test.describe('item statistics', () => {
  test('shows totals for the currently visible home items', async ({ page }) => {
    const stamp = Date.now();
    const alphaName = `Statistics Alpha ${stamp}`;
    const betaName = `Statistics Beta ${stamp}`;
    const alphaTag = `statsalpha${stamp}`;

    await createItemManually(page, {
      name: alphaName,
      size: DEFAULT_ITEM_SIZE,
      tags: `${alphaTag},statistics`,
      color: 'black',
      material: 'metal',
      purchaseDate: '2026-04-20',
      purchasePrice: '10.50',
      weight: '1.25',
    });

    await createItemManually(page, {
      name: betaName,
      size: 'L',
      tags: `statsbeta${stamp},statistics`,
      color: 'blue',
      material: 'cotton',
      purchaseDate: '2026-04-21',
      purchasePrice: '99.90',
      weight: '3.50',
    });

    await page.getByTestId('home-search-input').fill(alphaTag);
    await expect(page.getByTestId('item-count-display')).toHaveText('1/2');
    await expect(page.getByTestId(/item-name-/).filter({ hasText: alphaName })).toHaveCount(1);
    await expect(page.getByTestId(/item-name-/).filter({ hasText: betaName })).toHaveCount(0);

    await page.getByTestId('item-statistics-link').click();

    await expect(page).toHaveURL(/\/statistics$/);
    await expect(page.getByTestId('item-statistics-page')).toBeVisible();
    await expect(page.getByTestId('item-statistics-visible-count')).toHaveText('1/2');
    await expect(page.getByTestId('item-statistics-total-weight')).toHaveText('1.25 kg');
    await expect(page.getByTestId('item-statistics-total-cost')).toHaveText('$10.50');
  });
});
