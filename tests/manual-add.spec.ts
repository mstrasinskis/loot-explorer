import { expect, test } from '@playwright/test';
import {
  DEFAULT_ANNUAL_USAGE_FREQUENCY,
  getAnnualUsageFrequencyLabel,
} from '../src/annualUsageFrequency';
import { createItemManually, ItemInput } from './utils/item-utils';
import { DEFAULT_ITEM_SIZE } from '../src/itemSize';
import {
  getPurchaseDateTimestampForOwnedForPreset,
  OWNED_FOR_PRESET_DEFINITIONS,
} from '../src/itemPurchaseDate';
import {
  getTodayDateInputValue,
  parseDateInputValue,
  toDateInputValue,
} from '../src/utils/dateInputUtils';
import {
  getStoredItemById,
  getStoredItemPhotoById,
  putItemPhotoRecord,
  putStoredItem,
  waitForSaccusDbStores,
} from './utils/db-utils';
import { expectNaturalImageSize, uploadRotatablePhoto } from './utils/photo-utils';
import { selectOptionByTestId } from './utils/select-utils';
import { setSliderIndexByTestId } from './utils/slider-utils';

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

const setOwnedForPreset = async (
  page: import('@playwright/test').Page,
  testId: string,
  preset: string,
) => {
  const presetIndex = OWNED_FOR_PRESET_DEFINITIONS.findIndex(
    (presetDefinition) => presetDefinition.value === preset,
  );
  if (presetIndex < 0) {
    throw new Error(`Unknown owned-for preset: ${preset}`);
  }

  await setSliderIndexByTestId(page, testId, presetIndex, OWNED_FOR_PRESET_DEFINITIONS.length);
};

test.describe('manual add flows', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/');
  });

  test('lets the user cancel manual add without creating an item', async ({ page }) => {
    await expect(page.getByTestId('home-add-menu-button')).toBeVisible();
    await expect(page.getByTestId('add-manually-link')).toHaveCount(0);

    await page.getByTestId('home-add-menu-button').click();
    await expect(page.getByTestId('home-add-action-bar')).toHaveAttribute('data-expanded', 'true');
    await page.getByTestId('add-manually-link').click();

    await expect(page).toHaveURL(/\/add-item$/);
    await expect(page.getByTestId('add-item-form')).toBeVisible();

    await page.getByTestId('item-name-input').fill(manualItem.name);
    await page.getByTestId('cancel-add-item-button').click();

    await expect(page).toHaveURL('/');
    await expect(page.getByTestId('empty-state')).toBeVisible();
    await expect(page.getByTestId(/item-name-/).filter({ hasText: manualItem.name })).toHaveCount(
      0,
    );
  });

  test('collapses the add actions after 10 seconds of inactivity', async ({ page }) => {
    await page.getByTestId('home-add-menu-button').click();

    await expect(page.getByTestId('add-manually-link')).toBeVisible();
    await expect(page.getByTestId('add-by-photo-button')).toBeVisible();
    await expect(page.getByTestId('home-add-action-bar')).toHaveAttribute('data-expanded', 'true');

    await page.waitForTimeout(10_500);

    await expect(page.getByTestId('home-add-menu-button')).toBeVisible();
    await expect(page.getByTestId('add-manually-link')).toHaveCount(0);
    await expect(page.getByTestId('add-by-photo-button')).toHaveCount(0);
    await expect(page.getByTestId('home-add-action-bar')).toHaveAttribute('data-expanded', 'false');
  });

  test('shows form tabs as a select on mobile', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/');
    await page.getByTestId('home-add-menu-button').click();
    await page.getByTestId('add-manually-link').click();

    await expect(page.getByTestId('item-tab-select')).toBeVisible();
    await expect(page.getByTestId('item-details-tab')).toBeHidden();
    await expect(page.getByTestId('item-name-input')).toBeVisible();
    await expect(page.getByTestId('capture-photo-button')).toHaveCount(0);
    await expect(page.getByTestId('item-annual-usage-frequency-slider')).toHaveCount(0);
    await expect(page.getByTestId('item-stored-in-select')).toHaveCount(0);

    await selectOptionByTestId(page, 'item-tab-select', 'photo');
    await expect(page.getByTestId('capture-photo-button')).toBeVisible();
    await expect(page.getByTestId('item-color-option-navy')).toBeVisible();
    await expect(page.getByTestId('item-name-input')).toHaveCount(0);

    await selectOptionByTestId(page, 'item-tab-select', 'usage');
    await expect(page.getByTestId('item-annual-usage-frequency-slider')).toBeVisible();
    await expect(page.getByTestId('capture-photo-button')).toHaveCount(0);
    await expect(page.getByTestId('item-stored-in-select')).toHaveCount(0);

    await selectOptionByTestId(page, 'item-tab-select', 'storage');
    await expect(page.getByTestId('item-stored-in-select')).toBeVisible();
    await expect(page.getByTestId('item-is-container-checkbox')).toBeVisible();
    await expect(page.getByTestId('item-annual-usage-frequency-slider')).toHaveCount(0);
    await expect(page.getByTestId('capture-photo-button')).toHaveCount(0);
  });

  test('lets the user manually add an item from the form', async ({ page }) => {
    await page.getByTestId('home-add-menu-button').click();
    await page.getByTestId('add-manually-link').click();
    await expect(page.getByTestId('item-owner-me-toggle')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('item-owner-input')).toHaveCount(0);
    await expect(page.getByTestId('item-purchase-date-mode-owned-for')).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await expect(page.getByTestId('item-purchase-date-owned-for-label')).toHaveText('Brand New');
    await page.getByTestId('item-usage-tab').click();
    await expect(page.getByTestId('item-annual-usage-frequency-label')).toHaveText(
      getAnnualUsageFrequencyLabel(DEFAULT_ANNUAL_USAGE_FREQUENCY),
    );
    await expect(page.getByTestId('item-purchase-date-mode-owned-for')).toHaveCount(0);
    await page.getByTestId('item-details-tab').click();
    await expect(page.getByTestId('item-purchase-date-input')).toHaveCount(0);

    await page.getByTestId('item-purchase-date-mode-date').click();
    await expect(page.getByTestId('item-purchase-date-input')).toHaveAttribute(
      'max',
      getTodayDateInputValue(),
    );
    await page.goto('/');

    const itemId = await createItemManually(page, manualItem);
    const storedItem = await getStoredItemById(page, itemId);

    expect(storedItem?.purchaseDateInput).toBe('date');
    expect(storedItem?.purchaseDate).toBe(parseDateInputValue(manualItem.purchaseDate));
    expect(storedItem?.owner).toBe('');
    expect(storedItem?.detected).toEqual({
      name: manualItem.name,
      owner: 'me',
      description: '',
      size: DEFAULT_ITEM_SIZE,
      tags: manualItem.tags.split(',').map((tag) => tag.trim()),
      color: manualItem.color,
      material: manualItem.material,
      weight: Number(manualItem.weight),
    });

    await page.getByTestId(`item-card-${itemId}`).click();
    await expect(page.getByTestId('item-detail-owner')).toHaveCount(0);
    await expect(page.getByTestId('item-detail-annual-usage-frequency')).toHaveText(
      getAnnualUsageFrequencyLabel(DEFAULT_ANNUAL_USAGE_FREQUENCY),
    );
  });

  test('defaults new items to owned-for mode and stores the selected age preset', async ({
    page,
  }) => {
    const ownedForItem: ItemInput = {
      ...manualItem,
      name: `Owned For Jacket ${Date.now()}`,
      purchaseDateInput: 'owned-for',
      ownedForPreset: '1w',
    };

    await page.getByTestId('home-add-menu-button').click();
    await page.getByTestId('add-manually-link').click();
    await expect(page.getByTestId('item-purchase-date-mode-owned-for')).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await expect(page.getByTestId('item-purchase-date-owned-for-label')).toHaveText('Brand New');
    await setOwnedForPreset(page, 'item-purchase-date-owned-for-slider', '1w');
    await expect(page.getByTestId('item-purchase-date-owned-for-label')).toHaveText('A week or so');
    await page.goto('/');

    const itemId = await createItemManually(page, ownedForItem);
    const storedItem = await getStoredItemById(page, itemId);
    const expectedPurchaseDate = parseDateInputValue(
      toDateInputValue(getPurchaseDateTimestampForOwnedForPreset('1w')),
    );

    expect(storedItem?.purchaseDateInput).toBe('owned-for');
    expect(storedItem?.purchaseDate).toBe(expectedPurchaseDate);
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
    await expect(page.getByTestId('item-detail-price')).toHaveText('🎁 Present');
    await expect(page.getByTestId('item-detail-monthly-cost')).toHaveCount(0);
  });

  test('rotates the preview photo in the add item form', async ({ page }) => {
    await page.getByTestId('home-add-menu-button').click();
    await page.getByTestId('add-manually-link').click();
    await page.getByTestId('item-photo-tab').click();
    await expect(page.getByTestId('item-rotate-left-button')).toBeDisabled();
    await expect(page.getByTestId('item-rotate-right-button')).toBeDisabled();

    await uploadRotatablePhoto(page, page.getByTestId('capture-photo-button'));

    const previewImage = page.getByTestId('item-photo-preview');
    await expectNaturalImageSize(previewImage, 60, 30);

    await page.getByTestId('item-rotate-left-button').click();
    await expectNaturalImageSize(previewImage, 30, 60);

    await page.getByTestId('item-rotate-right-button').click();
    await expectNaturalImageSize(previewImage, 60, 30);
  });

  test('hydrates missing thumbnail fields for existing item photo records', async ({ page }) => {
    const now = Date.now();
    const itemId = `thumbnail-migration-${now}`;
    const photo =
      'data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSI2MCIgaGVpZ2h0PSIzMCI+PHJlY3Qgd2lkdGg9IjYwIiBoZWlnaHQ9IjMwIiBmaWxsPSIjMTIzNDU2IiAvPjwvc3ZnPg==';

    await waitForSaccusDbStores(page);
    await putStoredItem(page, {
      id: itemId,
      creationTime: now,
      lastEditedTime: now,
      name: `Thumbnail Migration Item ${now}`,
      owner: 'me',
      description: 'Item with detected metadata and a missing thumbnail.',
      size: 'L',
      tags: ['thumbnail', 'migration'],
      color: 'green',
      material: 'canvas',
      purchaseDate: now,
      purchaseDateInput: 'date',
      purchasePrice: 44,
      isPresent: false,
      weight: 1.25,
      detected: {
        name: `Thumbnail Migration Item ${now}`,
        owner: 'me',
        description: 'Item with detected metadata and a missing thumbnail.',
        size: 'L',
        tags: ['thumbnail', 'migration'],
        color: 'green',
        material: 'canvas',
        weight: 1.25,
      },
    });
    await putItemPhotoRecord(page, {
      itemId,
      photo,
      updatedAt: now,
    });

    await page.reload();
    await expect(page.getByTestId(`item-card-${itemId}`)).toBeVisible();

    let storedThumbnail: string | null = null;
    await expect
      .poll(async () => {
        const storedPhoto = await getStoredItemPhotoById(page, itemId);
        storedThumbnail = typeof storedPhoto?.thumbnail === 'string' ? storedPhoto.thumbnail : null;
        return storedThumbnail;
      })
      .not.toBeNull();
    await expect(page.getByTestId(`item-thumbnail-${itemId}`)).toHaveAttribute(
      'src',
      storedThumbnail as string,
    );
  });
});
