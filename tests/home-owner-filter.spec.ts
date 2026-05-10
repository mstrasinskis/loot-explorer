import { expect, test } from '@playwright/test';
import { createItemManually } from './utils/item-utils';
import { DEFAULT_ITEM_SIZE } from '../src/itemSize';

test.describe('home owner filter', () => {
  test('shows only my stuff when the toggle is selected', async ({ page }) => {
    const createdAt = Date.now();
    const myItemName = `My Owner Filter Item ${createdAt}`;
    const otherItemName = `Other Owner Filter Item ${createdAt}`;

    await createItemManually(page, {
      name: myItemName,
      owner: 'me',
      description: 'Item owned by me.',
      size: DEFAULT_ITEM_SIZE,
      tags: 'owner, mine',
      color: 'green',
      material: 'cotton',
      purchaseDate: '2026-01-10',
      purchasePrice: '20',
      weight: '0.30',
    });

    await expect(page.getByTestId('home-only-my-stuff-toggle')).toHaveCount(0);

    await createItemManually(page, {
      name: otherItemName,
      owner: 'alex',
      description: 'Item owned by someone else.',
      size: DEFAULT_ITEM_SIZE,
      tags: 'owner, borrowed',
      color: 'blue',
      material: 'canvas',
      purchaseDate: '2026-01-11',
      purchasePrice: '30',
      weight: '0.45',
    });

    await expect(page.getByTestId('home-only-my-stuff-toggle')).toBeVisible();
    await expect(page.getByTestId('home-only-my-stuff-toggle')).toContainText('Only mine');
    await expect(page.getByTestId('home-only-my-stuff-toggle')).toHaveAttribute(
      'aria-checked',
      'false',
    );
    await expect(page.getByTestId(/item-name-/).filter({ hasText: myItemName })).toHaveCount(1);
    await expect(page.getByTestId(/item-name-/).filter({ hasText: otherItemName })).toHaveCount(1);

    await page.getByTestId('home-only-my-stuff-toggle').click();

    await expect(page.getByTestId('home-only-my-stuff-toggle')).toHaveAttribute(
      'aria-checked',
      'true',
    );
    await expect(page.getByTestId('item-count-display')).toHaveText('1/2');
    await expect(page.getByTestId(/item-name-/).filter({ hasText: myItemName })).toHaveCount(1);
    await expect(page.getByTestId(/item-name-/).filter({ hasText: otherItemName })).toHaveCount(0);

    await page.getByTestId('home-only-my-stuff-toggle').click();

    await expect(page.getByTestId('home-only-my-stuff-toggle')).toHaveAttribute(
      'aria-checked',
      'false',
    );
    await expect(page.getByTestId(/item-name-/).filter({ hasText: otherItemName })).toHaveCount(1);
  });
});
