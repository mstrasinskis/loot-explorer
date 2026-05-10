import { expect, test } from '@playwright/test';
import { createItemManually } from './utils/item-utils';
import { DEFAULT_ITEM_SIZE } from '../src/itemSize';
import { calculateCostPerUse } from '../src/utils/itemCostUtils';

const parseCostPerUseValue = (text: string): number => {
  const match = text.match(/\$([0-9]+(?:\.[0-9]+)?)/);
  expect(match).not.toBeNull();

  return Number(match?.[1] ?? '0');
};

test.describe('cost per use display', () => {
  test('shows cost per use on the home card and item detail', async ({ page }) => {
    const item = {
      name: `Cost Per Use Item ${Date.now()}`,
      size: DEFAULT_ITEM_SIZE,
      tags: 'finance,usage',
      color: 'silver',
      material: 'metal',
      purchaseDate: '2025-01-01',
      purchasePrice: '120',
      annualUpkeep: '24',
      annualUsageFrequency: 7 as const,
      weight: '1.2',
    };

    await createItemManually(page, item);

    const itemNameLocator = page
      .getByTestId(/item-name-/)
      .filter({ hasText: item.name })
      .first();
    const nameTestId = await itemNameLocator.getAttribute('data-test-id');
    expect(nameTestId).not.toBeNull();

    const itemId = (nameTestId as string).replace('item-name-', '');
    const purchaseDateTimestamp = new Date(item.purchaseDate).getTime();

    const expectedHomeCostPerUse = calculateCostPerUse(
      Number(item.purchasePrice),
      purchaseDateTimestamp,
      Number(item.annualUpkeep),
      item.annualUsageFrequency,
      Date.now(),
    );

    const homeCostPerUseLocator = page.getByTestId(`item-cost-per-use-${itemId}`);
    await expect(homeCostPerUseLocator).toBeVisible();
    await expect(homeCostPerUseLocator).toContainText('/use');
    const homeCostPerUseText = (await homeCostPerUseLocator.textContent()) ?? '';
    const homeCostPerUseValue = parseCostPerUseValue(homeCostPerUseText);
    expect(homeCostPerUseValue).toBeCloseTo(expectedHomeCostPerUse, 1);

    await itemNameLocator.click();
    await expect(page.getByTestId('item-detail-page')).toBeVisible();

    const expectedDetailCostPerUse = calculateCostPerUse(
      Number(item.purchasePrice),
      purchaseDateTimestamp,
      Number(item.annualUpkeep),
      item.annualUsageFrequency,
      Date.now(),
    );
    const detailCostPerUseLocator = page.getByTestId('item-detail-cost-per-use');
    await expect(detailCostPerUseLocator).toBeVisible();
    await expect(detailCostPerUseLocator).toContainText('/use');
    const detailCostPerUseText = (await detailCostPerUseLocator.textContent()) ?? '';
    const detailCostPerUseValue = parseCostPerUseValue(detailCostPerUseText);
    expect(detailCostPerUseValue).toBeCloseTo(expectedDetailCostPerUse, 1);
  });
});
