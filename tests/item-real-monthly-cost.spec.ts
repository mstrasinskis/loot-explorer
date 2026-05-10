import { expect, test } from '@playwright/test';
import { createItemManually } from './utils/item-utils';
import { DEFAULT_ITEM_SIZE } from '../src/itemSize';
import { calculateRealMonthlyCost } from '../src/utils/itemCostUtils';

const parseMonthlyCostValue = (text: string): number => {
  const match = text.match(/\$([0-9]+(?:\.[0-9]+)?)/);
  expect(match).not.toBeNull();

  return Number(match?.[1] ?? '0');
};

test.describe('real monthly cost display', () => {
  test('shows real monthly cost on home card and item detail', async ({ page }) => {
    const item = {
      name: `Monthly Cost Item ${Date.now()}`,
      size: DEFAULT_ITEM_SIZE,
      tags: 'finance,cost',
      color: 'silver',
      material: 'metal',
      purchaseDate: '2025-01-01',
      purchasePrice: '120',
      annualUpkeep: '24',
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

    const expectedHomeMonthlyCost = calculateRealMonthlyCost(
      Number(item.purchasePrice),
      purchaseDateTimestamp,
      Number(item.annualUpkeep),
      Date.now(),
    );

    const homeMonthlyCostLocator = page.getByTestId(`item-monthly-cost-${itemId}`);
    await expect(homeMonthlyCostLocator).toBeVisible();
    await expect(homeMonthlyCostLocator).toContainText('/mo');
    const homeMonthlyCostText = (await homeMonthlyCostLocator.textContent()) ?? '';
    const homeMonthlyCostValue = parseMonthlyCostValue(homeMonthlyCostText);
    expect(homeMonthlyCostValue).toBeCloseTo(expectedHomeMonthlyCost, 1);

    await itemNameLocator.click();
    await expect(page.getByTestId('item-detail-page')).toBeVisible();

    const expectedDetailMonthlyCost = calculateRealMonthlyCost(
      Number(item.purchasePrice),
      purchaseDateTimestamp,
      Number(item.annualUpkeep),
      Date.now(),
    );
    const detailMonthlyCostLocator = page.getByTestId('item-detail-monthly-cost');
    await expect(detailMonthlyCostLocator).toBeVisible();
    await expect(detailMonthlyCostLocator).toContainText('/mo');
    const detailMonthlyCostText = (await detailMonthlyCostLocator.textContent()) ?? '';
    const detailMonthlyCostValue = parseMonthlyCostValue(detailMonthlyCostText);
    expect(detailMonthlyCostValue).toBeCloseTo(expectedDetailMonthlyCost, 1);
  });
});
