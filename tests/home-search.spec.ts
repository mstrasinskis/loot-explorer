import { expect, test, type Page } from '@playwright/test';
import { createItemManually } from './utils/item-utils';
import { DEFAULT_ITEM_SIZE, getItemSizeDisplayName } from '../src/itemSize';

const expectVisibleByName = async (page: Page, name: string, visible: boolean) => {
  const locator = page.getByTestId(/item-name-/).filter({ hasText: name });
  await expect(locator).toHaveCount(visible ? 1 : 0);
};

test.describe('home search', () => {
  test('filters items by textual fields and persists the query', async ({ page }) => {
    const stamp = Date.now();
    const alphaName = `Search Alpha ${stamp}`;
    const betaName = `Search Beta ${stamp}`;
    const alphaOwner = `alpha-owner-${stamp}`;
    const alphaDescription = `alpha-description-${stamp}`;
    const alphaTag = `alphatag${stamp}`;

    await createItemManually(page, {
      name: alphaName,
      owner: alphaOwner,
      description: alphaDescription,
      size: 'XL',
      tags: `${alphaTag},travel`,
      color: 'rose gold',
      material: 'ceramic',
      purchaseDate: '2026-04-15',
      purchasePrice: '55',
      weight: '1.3',
    });

    await createItemManually(page, {
      name: betaName,
      owner: 'beta-owner',
      description: 'beta-description',
      size: DEFAULT_ITEM_SIZE,
      tags: 'beta,office',
      color: 'black',
      material: 'metal',
      purchaseDate: '2026-04-16',
      purchasePrice: '65',
      weight: '0.8',
    });

    const searchInput = page.getByTestId('home-search-input');
    await expect(searchInput).toBeVisible();

    const alphaQueries = [
      alphaName.toLowerCase(),
      alphaOwner.toUpperCase(),
      alphaDescription,
      alphaTag,
      'rose gold',
      'ceramic',
      'xl',
      getItemSizeDisplayName('XL'),
    ];

    for (const query of alphaQueries) {
      await searchInput.fill(query);
      await expectVisibleByName(page, alphaName, true);
      await expectVisibleByName(page, betaName, false);
    }

    await searchInput.fill('beta-owner');
    await expectVisibleByName(page, alphaName, false);
    await expectVisibleByName(page, betaName, true);

    await page.reload();
    await expect(searchInput).toHaveValue('beta-owner');
    await expectVisibleByName(page, alphaName, false);
    await expectVisibleByName(page, betaName, true);
  });

  test('supports comma-separated search terms with trimmed whitespace', async ({ page }) => {
    const stamp = Date.now();
    const hatName = `Trail Hut ${stamp}`;
    const capName = `City Cap ${stamp}`;
    const scarfName = `Warm Scarf ${stamp}`;

    await createItemManually(page, {
      name: hatName,
      owner: 'me',
      description: 'Mountain shelter gear',
      size: 'S',
      tags: 'outdoor, hiking',
      color: 'green',
      material: 'canvas',
      purchaseDate: '2026-04-15',
      purchasePrice: '42',
      weight: '0.7',
    });

    await createItemManually(page, {
      name: capName,
      owner: 'me',
      description: 'Compact city headwear',
      size: 'M',
      tags: 'urban, summer',
      color: 'blue',
      material: 'cotton',
      purchaseDate: '2026-04-16',
      purchasePrice: '25',
      weight: '0.3',
    });

    await createItemManually(page, {
      name: scarfName,
      owner: 'me',
      description: 'Cold weather accessory',
      size: 'L',
      tags: 'winter, soft',
      color: 'red',
      material: 'wool',
      purchaseDate: '2026-04-17',
      purchasePrice: '30',
      weight: '0.2',
    });

    const searchInput = page.getByTestId('home-search-input');
    await searchInput.fill('hut,   cap ');

    await expectVisibleByName(page, hatName, true);
    await expectVisibleByName(page, capName, true);
    await expectVisibleByName(page, scarfName, false);

    await page.reload();
    await expect(searchInput).toHaveValue('hut,   cap ');
    await expectVisibleByName(page, hatName, true);
    await expectVisibleByName(page, capName, true);
    await expectVisibleByName(page, scarfName, false);

    await searchInput.fill('hut, cap, -city');
    await expectVisibleByName(page, hatName, true);
    await expectVisibleByName(page, capName, false);
    await expectVisibleByName(page, scarfName, false);

    await page.reload();
    await expect(searchInput).toHaveValue('hut, cap, -city');
    await expectVisibleByName(page, hatName, true);
    await expectVisibleByName(page, capName, false);
    await expectVisibleByName(page, scarfName, false);

    await searchInput.fill('-scarf');
    await expectVisibleByName(page, hatName, true);
    await expectVisibleByName(page, capName, true);
    await expectVisibleByName(page, scarfName, false);
  });
});
