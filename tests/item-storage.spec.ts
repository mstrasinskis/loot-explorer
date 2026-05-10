import { expect, test } from '@playwright/test';
import { DEFAULT_ITEM_SIZE } from '../src/itemSize';
import { createItemManually } from './utils/item-utils';
import { getStoredItemById } from './utils/db-utils';
import { expectSelectValue } from './utils/select-utils';

test.describe('item storage fields', () => {
  test('marks container items and stores another item in a selected container', async ({
    page,
  }) => {
    const createdAt = Date.now();
    const containerName = `Storage Bin ${createdAt}`;
    const storedItemName = `Travel Charger ${createdAt}`;

    const containerId = await createItemManually(page, {
      name: containerName,
      description: 'A container used to verify item storage relationships.',
      size: DEFAULT_ITEM_SIZE,
      tags: 'storage, bin',
      color: 'blue',
      material: 'plastic',
      purchaseDate: '2026-02-01',
      purchasePrice: '18.00',
      isContainer: true,
      weight: '0.80',
    });

    await expect(page.getByTestId(`item-container-badge-${containerId}`)).toBeVisible();

    const storedItemId = await createItemManually(page, {
      name: storedItemName,
      description: 'Small item stored in the bin.',
      size: 'XS',
      tags: 'electronics, travel',
      color: 'black',
      material: 'plastic',
      purchaseDate: '2026-03-01',
      purchasePrice: '24.50',
      storedIn: containerId,
      weight: '0.10',
    });

    let storedItem = await getStoredItemById(page, storedItemId);
    expect(storedItem?.storedIn).toBe(containerId);
    expect(storedItem?.isContainer).toBe(false);

    await page.getByTestId(`item-card-${storedItemId}`).click();
    await expect(page.getByTestId('item-detail-container-badge')).toHaveCount(0);
    await page.getByTestId('edit-item-link').click();

    await expect(page.getByTestId('edit-item-name-input')).toBeVisible();
    await expect(page.getByTestId('edit-item-photo-tab')).toHaveCount(0);
    await expect(page.getByTestId('edit-item-photo-button')).toHaveCount(0);
    await expect(page.getByTestId('edit-item-photo-preview')).toHaveCount(0);
    await expect(page.getByTestId('edit-item-color-option-black')).toBeVisible();
    await expect(page.getByTestId('edit-item-annual-usage-frequency-slider')).toHaveCount(0);
    await expect(page.getByTestId('edit-item-stored-in-select')).toHaveCount(0);

    await page.getByTestId('edit-item-usage-tab').click();
    await expect(page.getByTestId('edit-item-annual-usage-frequency-slider')).toBeVisible();
    await expect(page.getByTestId('edit-item-usage-history-empty')).toBeVisible();
    await expect(page.getByTestId('edit-item-name-input')).toHaveCount(0);
    await expect(page.getByTestId('edit-item-stored-in-select')).toHaveCount(0);
    await expect(page.getByTestId('edit-item-photo-preview')).toHaveCount(0);
    await expect(page.getByTestId('edit-item-color-option-black')).toHaveCount(0);

    await page.getByTestId('edit-item-storage-tab').click();
    await expectSelectValue(page, 'edit-item-stored-in-select', containerId);
    await expect(page.getByTestId('edit-item-is-container-checkbox')).toHaveAttribute(
      'aria-checked',
      'false',
    );
    await expect(page.getByTestId('edit-item-name-input')).toHaveCount(0);
    await expect(page.getByTestId('edit-item-annual-usage-frequency-slider')).toHaveCount(0);
    await expect(page.getByTestId('edit-item-photo-preview')).toHaveCount(0);
    await expect(page.getByTestId('edit-item-color-option-black')).toHaveCount(0);
    await page.getByTestId('edit-item-storage-info-toggle').click();
    await expect(page.getByTestId('edit-item-storage-info-description')).toContainText(
      'Mark an item as a container',
    );

    await page.getByTestId('edit-item-is-container-checkbox').click();
    await expect(page.getByTestId('edit-item-is-container-checkbox')).toHaveAttribute(
      'aria-checked',
      'true',
    );
    await expect(page.getByTestId('edit-item-save-button')).toBeEnabled();
    await page.getByTestId('edit-item-save-button').click();
    await expect(page).toHaveURL(/\/item\//);
    await expect(page.getByTestId('item-detail-container-badge')).toBeVisible();

    storedItem = await getStoredItemById(page, storedItemId);
    expect(storedItem?.storedIn).toBe(containerId);
    expect(storedItem?.isContainer).toBe(true);

    await page.goto('/');
    await expect(page.getByTestId(`item-container-badge-${storedItemId}`)).toBeVisible();
  });
});
