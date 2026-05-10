import { expect, test, type Page } from '@playwright/test';
import { getAnnualUsageFrequencyLabel } from '../src/annualUsageFrequency';
import { createItemManually } from './utils/item-utils';
import { setAnnualUsageFrequency } from './utils/item-utils';
import { DEFAULT_ITEM_SIZE, getItemSizeDisplayName } from '../src/itemSize';
import { expectNaturalImageSize, uploadRotatablePhoto } from './utils/photo-utils';
import {
  getStoredItemById,
  getStoredItemPhotoById,
  putItemPhotoRecord,
  putStoredItem,
  waitForSaccusDbStores,
} from './utils/db-utils';
import { expectSelectValue, selectOptionByTestId } from './utils/select-utils';

const toTestIdPart = (value: string): string =>
  value
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/(^-|-$)/g, '');

const createSvgDataUrl = (width: number, height: number, color: string): string => {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"><rect width="${width}" height="${height}" fill="${color}" /></svg>`;
  return `data:image/svg+xml;base64,${Buffer.from(svg).toString('base64')}`;
};

const fillOwnerAsNotMe = async (page: Page, testIdPrefix: string, owner: string): Promise<void> => {
  await page.getByTestId(`${testIdPrefix}-owner-not-me-toggle`).click();
  await expect(page.getByTestId(`${testIdPrefix}-owner-not-me-toggle`)).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await page.getByTestId(`${testIdPrefix}-owner-input`).fill(owner);
};

test.describe('item management flows', () => {
  test('edits a created item and persists changed fields', async ({ page }) => {
    const initial = {
      name: `Travel Jacket Initial ${Date.now()}`,
      owner: 'me',
      description: 'Initial shell jacket for rainy trips',
      size: DEFAULT_ITEM_SIZE,
      tags: 'outerwear, travel, rain',
      color: 'black',
      material: 'canvas',
      purchaseDate: '2026-01-10',
      purchasePrice: '115.40',
      annualUpkeep: '12',
      weight: '1.10',
    };

    const edited = {
      name: `Travel Jacket Edited ${Date.now()}`,
      owner: 'alex',
      description: 'Edited lightweight jacket for spring commuting',
      size: 'L',
      tags: 'urban, spring, daily',
      color: 'olive',
      material: 'cotton',
      purchaseDate: '2026-03-05',
      purchasePrice: '149.90',
      annualUpkeep: '36',
      annualUsageFrequency: 7,
      weight: '1.35',
    };

    const itemId = await createItemManually(page, initial);

    await page
      .getByTestId(/item-name-/)
      .filter({ hasText: initial.name })
      .click();
    await expect(page.getByTestId('item-detail-page')).toBeVisible();
    await page.getByTestId('edit-item-link').click();

    await expect(page.getByTestId('edit-item-form')).toBeVisible();
    await expect(page.getByTestId('edit-item-save-button')).toBeDisabled();
    await page.getByTestId('edit-item-name-input').fill(edited.name);
    await expect(page.getByTestId('edit-item-save-button')).toBeEnabled();
    await fillOwnerAsNotMe(page, 'edit-item', edited.owner);
    await page.getByTestId('edit-item-description-input').fill(edited.description);
    await selectOptionByTestId(page, 'edit-item-size-select', edited.size);
    await page.getByTestId('edit-item-tags-input').fill(edited.tags);
    await selectOptionByTestId(page, 'edit-item-material-select', edited.material);
    await page.getByTestId('edit-item-purchase-date-input').fill(edited.purchaseDate);
    await page.getByTestId('edit-item-price-input').fill(edited.purchasePrice);
    await page.getByTestId('edit-item-annual-upkeep-input').fill(edited.annualUpkeep);
    await page.getByTestId('edit-item-weight-input').fill(edited.weight);
    await page.getByTestId(`edit-item-color-option-${toTestIdPart(edited.color)}`).click();
    await page.getByTestId('edit-item-usage-tab').click();
    await setAnnualUsageFrequency(
      page,
      'edit-item-annual-usage-frequency-slider',
      edited.annualUsageFrequency,
    );
    await page.getByTestId('edit-item-save-button').click();

    await expect(page).toHaveURL(/\/item\//);
    await expect(page.getByTestId('item-detail-name')).toHaveText(edited.name);
    await expect(page.getByTestId('item-detail-tags')).toContainText('urban');
    await expect(page.getByTestId('item-detail-color')).toHaveAttribute('aria-label', edited.color);
    await expect(page.getByTestId('item-detail-size')).toHaveText(
      getItemSizeDisplayName(edited.size),
    );
    await expect(page.getByTestId('item-detail-owner')).toHaveText(edited.owner);
    await expect(page.getByTestId('item-detail-material')).toHaveText(edited.material);
    await expect(page.getByTestId('item-detail-weight')).toHaveText(`${Number(edited.weight)} kg`);
    await expect(page.getByTestId('item-detail-price')).toHaveText(
      `$${Number(edited.purchasePrice).toFixed(2)}`,
    );
    await expect(page.getByTestId('item-detail-annual-upkeep')).toHaveText(
      `$${Number(edited.annualUpkeep).toFixed(2)}/yr`,
    );
    await expect(page.getByTestId('item-detail-annual-usage-frequency')).toHaveText(
      getAnnualUsageFrequencyLabel(edited.annualUsageFrequency),
    );

    const storedEditedItem = await getStoredItemById(page, itemId);
    expect(storedEditedItem?.annualUpkeep).toBe(Number(edited.annualUpkeep));
    expect(storedEditedItem?.annualUsageFrequency).toBe(edited.annualUsageFrequency);

    await page.getByTestId('edit-item-link').click();
    await expect(page.getByTestId('edit-item-owner-not-me-toggle')).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await expect(page.getByTestId('edit-item-owner-input')).toHaveValue(edited.owner);
    await expect(page.getByTestId('edit-item-description-input')).toHaveValue(edited.description);
    await expectSelectValue(page, 'edit-item-size-select', edited.size);
    await expect(page.getByTestId('edit-item-annual-upkeep-input')).toHaveValue(
      edited.annualUpkeep,
    );
    await page.getByTestId('edit-item-usage-tab').click();
    await expect(page.getByTestId('edit-item-annual-usage-frequency-label')).toHaveText(
      getAnnualUsageFrequencyLabel(edited.annualUsageFrequency),
    );
    await page.getByTestId('edit-item-back-link').click();

    await page.goto('/');
    await expect(page.getByTestId(/item-name-/).filter({ hasText: edited.name })).toHaveCount(1);
    await expect(page.getByTestId(/item-name-/).filter({ hasText: initial.name })).toHaveCount(0);
  });

  test('does not persist changes when edit is cancelled', async ({ page }) => {
    const initial = {
      name: `Laptop Sleeve ${Date.now()}`,
      owner: 'me',
      description: 'Protective sleeve used for travel',
      size: 'S',
      tags: 'electronics, protection',
      color: 'gray',
      material: 'synthetic',
      purchaseDate: '2025-12-21',
      purchasePrice: '29.99',
      weight: '0.42',
    };

    const edited = {
      name: `Laptop Sleeve Edited ${Date.now()}`,
      owner: 'sam',
      description: 'Should not persist when edit is cancelled',
      size: 'XL',
      tags: 'office, commute',
      color: 'orange',
      material: 'leather',
      purchaseDate: '2026-02-02',
      purchasePrice: '64.50',
      weight: '0.65',
    };

    await createItemManually(page, initial);

    await page
      .getByTestId(/item-name-/)
      .filter({ hasText: initial.name })
      .click();
    await expect(page.getByTestId('item-detail-page')).toBeVisible();
    await page.getByTestId('edit-item-link').click();

    await expect(page.getByTestId('edit-item-form')).toBeVisible();
    await page.getByTestId('edit-item-name-input').fill(edited.name);
    await fillOwnerAsNotMe(page, 'edit-item', edited.owner);
    await page.getByTestId('edit-item-description-input').fill(edited.description);
    await selectOptionByTestId(page, 'edit-item-size-select', edited.size);
    await page.getByTestId('edit-item-tags-input').fill(edited.tags);
    await selectOptionByTestId(page, 'edit-item-material-select', edited.material);
    await page.getByTestId('edit-item-purchase-date-input').fill(edited.purchaseDate);
    await page.getByTestId('edit-item-price-input').fill(edited.purchasePrice);
    await page.getByTestId('edit-item-weight-input').fill(edited.weight);
    await page.getByTestId(`edit-item-color-option-${toTestIdPart(edited.color)}`).click();
    await page.getByTestId('edit-item-back-link').click();

    await expect(page).toHaveURL(/\/item\//);
    await expect(page.getByTestId('item-detail-name')).toHaveText(initial.name);
    await expect(page.getByTestId('item-detail-tags')).toContainText('electronics');
    await expect(page.getByTestId('item-detail-color')).toHaveAttribute(
      'aria-label',
      initial.color,
    );
    await expect(page.getByTestId('item-detail-size')).toHaveText(
      getItemSizeDisplayName(initial.size),
    );
    await expect(page.getByTestId('item-detail-owner')).toHaveCount(0);
    await expect(page.getByTestId('item-detail-material')).toHaveText(initial.material);
    await expect(page.getByTestId('item-detail-weight')).toHaveText(`${Number(initial.weight)} kg`);
    await expect(page.getByTestId('item-detail-price')).toHaveText(
      `$${Number(initial.purchasePrice).toFixed(2)}`,
    );

    await page.goto('/');
    await expect(page.getByTestId(/item-name-/).filter({ hasText: initial.name })).toHaveCount(1);
    await expect(page.getByTestId(/item-name-/).filter({ hasText: edited.name })).toHaveCount(0);
  });

  test('treats stored owner "me" as the empty owner value on read', async ({ page }) => {
    const now = Date.now();
    const itemId = `owner-migration-${now}`;
    const itemName = `Owner Migration Item ${now}`;

    await page.goto('/');
    await waitForSaccusDbStores(page);
    await putStoredItem(page, {
      id: itemId,
      creationTime: now,
      lastEditedTime: now,
      name: itemName,
      owner: 'me',
      description: 'Stored item with legacy owner value.',
      size: DEFAULT_ITEM_SIZE,
      tags: ['owner', 'migration'],
      color: 'blue',
      material: 'cotton',
      purchaseDate: now,
      purchaseDateInput: 'date',
      purchasePrice: 12,
      isPresent: false,
      weight: 0.2,
      detected: {
        name: itemName,
        owner: 'me',
        description: 'Stored item with legacy owner value.',
        size: DEFAULT_ITEM_SIZE,
        tags: ['owner', 'migration'],
        color: 'blue',
        material: 'cotton',
        weight: 0.2,
      },
    });
    await page.reload();

    await page.getByTestId(`item-card-${itemId}`).click();
    await expect(page.getByTestId('item-detail-owner')).toHaveCount(0);
    await page.getByTestId('edit-item-link').click();
    await expect(page.getByTestId('edit-item-owner-me-toggle')).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await expect(page.getByTestId('edit-item-owner-input')).toHaveCount(0);

    await page.getByTestId('edit-item-name-input').fill(`${itemName} Updated`);
    await page.getByTestId('edit-item-save-button').click();
    await expect(page).toHaveURL(/\/item\//);

    const storedItem = await getStoredItemById(page, itemId);
    expect(storedItem?.owner).toBe('');
  });

  test('deletes one created item while keeping other items', async ({ page }) => {
    const itemToDelete = {
      name: `Delete Target ${Date.now()}`,
      owner: 'me',
      description: 'Temporary item to delete',
      size: 'L',
      tags: 'winter, coat',
      color: 'blue',
      material: 'denim',
      purchaseDate: '2026-01-01',
      purchasePrice: '88.00',
      weight: '0.95',
    };

    const itemToKeep = {
      name: `Keep Target ${Date.now()}`,
      owner: 'me',
      description: 'Control item that should remain',
      size: 'S',
      tags: 'summer, shirt',
      color: 'white',
      material: 'cotton',
      purchaseDate: '2026-01-02',
      purchasePrice: '19.50',
      weight: '0.25',
    };

    await createItemManually(page, itemToDelete);
    await createItemManually(page, itemToKeep);

    await expect(page.getByTestId(/item-name-/).filter({ hasText: itemToDelete.name })).toHaveCount(
      1,
    );
    await expect(page.getByTestId(/item-name-/).filter({ hasText: itemToKeep.name })).toHaveCount(
      1,
    );

    await page
      .getByTestId(/item-name-/)
      .filter({ hasText: itemToDelete.name })
      .click();
    await expect(page.getByTestId('item-detail-page')).toBeVisible();

    await page.getByTestId('delete-item-button').click();
    await expect(page.getByTestId('app-dialog-title')).toHaveText('Delete item?');
    await page.getByTestId('app-dialog-confirm-button').click();

    await expect(page).toHaveURL('/');
    await expect(page.getByTestId(/item-name-/).filter({ hasText: itemToDelete.name })).toHaveCount(
      0,
    );
    await expect(page.getByTestId(/item-name-/).filter({ hasText: itemToKeep.name })).toHaveCount(
      1,
    );
  });

  test('marks an edited item as a present and zeroes the stored price', async ({ page }) => {
    const item = {
      name: `Present Edit Target ${Date.now()}`,
      owner: 'me',
      description: 'Item that will be converted into a present',
      size: DEFAULT_ITEM_SIZE,
      tags: 'present, jacket',
      color: 'navy',
      material: 'cotton',
      purchaseDate: '2026-02-10',
      purchasePrice: '120.00',
      weight: '1.00',
    };

    const itemId = await createItemManually(page, item);

    await page.getByTestId(`item-card-${itemId}`).click();
    await expect(page.getByTestId('item-detail-price')).toHaveText('$120.00');
    await page.getByTestId('edit-item-link').click();

    await page.getByTestId('edit-item-present-toggle').click();
    await expect(page.getByTestId('edit-item-present-label')).toHaveText('Present');
    await expect(page.getByTestId('edit-item-price-input')).toHaveCount(0);
    await expect(page.getByTestId('edit-item-save-button')).toBeEnabled();
    await page.getByTestId('edit-item-save-button').click();

    await expect(page).toHaveURL(/\/item\//);
    await expect(page.getByTestId('item-detail-present-badge')).toBeVisible();
    await expect(page.getByTestId('item-detail-price')).toHaveText('🎁 Present');
    await expect(page.getByTestId('item-detail-monthly-cost')).toHaveCount(0);

    await page.getByTestId('back-to-collection-link').click();
    await expect(page.getByTestId(`item-present-badge-${itemId}`)).toBeVisible();
    await expect(page.getByTestId(`item-price-${itemId}`)).toHaveText('Present');
    await expect(page.getByTestId(`item-monthly-cost-${itemId}`)).toHaveCount(0);
  });

  test.skip('pauses usage, logs paused single uses, and edits usage history', async ({ page }) => {
    const item = {
      name: `Usage History Target ${Date.now()}`,
      owner: 'me',
      description: 'Seasonal item used to verify pause and resume controls',
      size: DEFAULT_ITEM_SIZE,
      tags: 'seasonal, usage',
      color: 'blue',
      material: 'synthetic',
      purchaseDate: '2026-01-10',
      purchasePrice: '90.00',
      weight: '0.75',
    };

    const itemId = await createItemManually(page, item);

    await page.getByTestId(`item-card-${itemId}`).click();
    await expect(page.getByTestId('item-detail-toggle-usage-button')).toHaveText('Pause Usage');
    await page.getByTestId('item-detail-toggle-usage-button').click();

    await expect(page.getByTestId('item-detail-paused-overlay')).toBeVisible();
    await expect(page.getByTestId('item-detail-toggle-usage-button')).toHaveText('Resume Usage');
    await expect(page.getByTestId('item-detail-just-used-button')).toBeVisible();

    let storedItem = await getStoredItemById(page, itemId);
    expect((storedItem?.usageHistory as unknown[][]).map((entry) => entry[1])).toEqual(['pause']);

    await page.getByTestId('item-detail-just-used-button').click();
    storedItem = await getStoredItemById(page, itemId);
    expect((storedItem?.usageHistory as unknown[][]).map((entry) => entry[1])).toEqual([
      'pause',
      'single-use',
    ]);

    await page.getByTestId('back-to-collection-link').click();
    await expect(page.getByTestId(`item-paused-overlay-${itemId}`)).toBeVisible();
    await page.getByTestId(`item-toggle-usage-${itemId}`).click();
    await expect(page.getByTestId(`item-paused-overlay-${itemId}`)).toHaveCount(0);

    storedItem = await getStoredItemById(page, itemId);
    expect((storedItem?.usageHistory as unknown[][]).map((entry) => entry[1])).toEqual([
      'pause',
      'single-use',
      'resume',
    ]);

    await page.getByTestId(`item-card-${itemId}`).click();
    await page.getByTestId('edit-item-link').click();
    await page.getByTestId('edit-item-usage-tab').click();
    await expect(page.getByTestId('edit-item-usage-history-entry-1')).toContainText('Pause');
    await expect(page.getByTestId('edit-item-usage-history-entry-2')).toContainText('Single Use');
    await expect(page.getByTestId('edit-item-usage-history-entry-3')).toContainText('Resume');

    await page.getByTestId('edit-item-usage-history-remove-1').click();
    await expect(page.getByTestId('edit-item-usage-history-empty')).toBeVisible();
    await expect(page.getByTestId('edit-item-save-button')).toBeEnabled();
    await page.getByTestId('edit-item-save-button').click();

    storedItem = await getStoredItemById(page, itemId);
    expect(storedItem?.usageHistory).toEqual([]);
  });

  test.skip('regenerates the thumbnail when the detail photo modal changes or rotates a photo', async ({
    page,
  }) => {
    const item = {
      name: `Rotate Edit Target ${Date.now()}`,
      owner: 'me',
      description: 'Item used to verify photo rotation in edit mode',
      size: DEFAULT_ITEM_SIZE,
      tags: 'rotate, edit',
      color: 'gray',
      material: 'metal',
      purchaseDate: '2026-02-10',
      purchasePrice: '45.00',
      weight: '0.80',
    };

    const itemId = await createItemManually(page, item);

    await page.getByTestId(`item-card-${itemId}`).click();
    await expect(page.getByTestId('item-detail-photo')).toHaveCount(0);
    await page.getByTestId('item-detail-photo-button').click();
    await expect(page.getByTestId('item-detail-photo-modal')).toBeVisible();

    await expect(page.getByTestId('item-detail-photo-modal-rotate-left-button')).toBeDisabled();
    await uploadRotatablePhoto(page, page.getByTestId('item-detail-photo-modal-capture-button'));

    const previewImage = page.getByTestId('item-detail-photo-modal-image');
    await expectNaturalImageSize(previewImage, 60, 30);
    await expect(page.getByTestId('item-detail-photo-modal-save-button')).toBeEnabled();
    await page.getByTestId('item-detail-photo-modal-save-button').click();
    await expect(page.getByTestId('item-detail-photo-modal')).toHaveCount(0);
    await expectNaturalImageSize(page.getByTestId('item-detail-photo'), 60, 30);

    const storedBeforeRotation = await getStoredItemPhotoById(page, itemId);
    expect(typeof storedBeforeRotation?.photo).toBe('string');
    expect(typeof storedBeforeRotation?.thumbnail).toBe('string');
    const photoBeforeRotation = storedBeforeRotation?.photo;
    const thumbnailBeforeRotation = storedBeforeRotation?.thumbnail;

    await page.getByTestId('item-detail-photo-button').click();
    await expect(page.getByTestId('item-detail-photo-modal')).toBeVisible();

    await page.getByTestId('item-detail-photo-modal-rotate-left-button').click();
    await expectNaturalImageSize(previewImage, 30, 60);
    await expect(page.getByTestId('item-detail-photo-modal-save-button')).toBeEnabled();

    await page.getByTestId('item-detail-photo-modal-save-button').click();
    await expect(page.getByTestId('item-detail-photo-modal')).toHaveCount(0);
    await expectNaturalImageSize(page.getByTestId('item-detail-photo'), 30, 60);

    const storedAfterRotation = await getStoredItemPhotoById(page, itemId);
    expect(storedAfterRotation?.photo).not.toBe(photoBeforeRotation);
    expect(storedAfterRotation?.thumbnail).not.toBe(thumbnailBeforeRotation);
    expect(typeof storedAfterRotation?.thumbnail).toBe('string');
  });

  test('uses the thumbnail on home cards and full photo on detail pages', async ({ page }) => {
    const now = Date.now();
    const itemId = `stored-photo-${now}`;
    const photo = createSvgDataUrl(80, 40, '#ef4444');
    const thumbnail = createSvgDataUrl(24, 24, '#2563eb');

    await page.goto('/');
    await waitForSaccusDbStores(page);
    await putStoredItem(page, {
      id: itemId,
      creationTime: now,
      lastEditedTime: now,
      name: `Thumbnail Source Item ${now}`,
      owner: 'me',
      description: 'Stored item used to verify image source selection.',
      size: DEFAULT_ITEM_SIZE,
      tags: ['thumbnail', 'detail'],
      color: 'blue',
      material: 'plastic',
      purchaseDate: now,
      purchaseDateInput: 'date',
      purchasePrice: 12,
      isPresent: false,
      weight: 0.2,
      detected: {
        name: `Thumbnail Source Item ${now}`,
        owner: 'me',
        description: 'Stored item used to verify image source selection.',
        size: DEFAULT_ITEM_SIZE,
        tags: ['thumbnail', 'detail'],
        color: 'blue',
        material: 'plastic',
        weight: 0.2,
      },
    });
    await putItemPhotoRecord(page, {
      itemId,
      photo,
      thumbnail,
      updatedAt: now,
    });
    await page.reload();

    await expect(page.getByTestId(`item-thumbnail-${itemId}`)).toHaveAttribute('src', thumbnail);
    await page.getByTestId(`item-card-${itemId}`).click();
    await expect(page.getByTestId('item-detail-photo')).toHaveAttribute('src', photo);
  });

  test.skip('opens the detail photo in a modal and closes it without leaving the page', async ({
    page,
  }) => {
    const now = Date.now();
    const itemId = `photo-modal-${now}`;
    const photo = createSvgDataUrl(80, 40, '#0f766e');

    await page.goto('/');
    await waitForSaccusDbStores(page);
    await putStoredItem(page, {
      id: itemId,
      creationTime: now,
      lastEditedTime: now,
      name: `Photo Modal Item ${now}`,
      owner: 'me',
      description: 'Stored item used to verify the detail photo modal.',
      size: DEFAULT_ITEM_SIZE,
      tags: ['photo', 'modal'],
      color: 'green',
      material: 'plastic',
      purchaseDate: now,
      purchaseDateInput: 'date',
      purchasePrice: 18,
      isPresent: false,
      weight: 0.4,
      detected: {
        name: `Photo Modal Item ${now}`,
        owner: 'me',
        description: 'Stored item used to verify the detail photo modal.',
        size: DEFAULT_ITEM_SIZE,
        tags: ['photo', 'modal'],
        color: 'green',
        material: 'plastic',
        weight: 0.4,
      },
    });
    await putItemPhotoRecord(page, {
      itemId,
      photo,
      updatedAt: now,
    });
    await page.reload();

    await page.getByTestId(`item-card-${itemId}`).click();
    await expect(page.getByTestId('item-detail-photo-button')).toBeVisible();

    await page.getByTestId('item-detail-photo-button').click();
    await expect(page.getByTestId('item-detail-photo-modal')).toBeVisible();
    await expect(page.getByTestId('item-detail-photo-modal-image')).toHaveAttribute('src', photo);
    await expectNaturalImageSize(page.getByTestId('item-detail-photo-modal-image'), 80, 40);

    await page.keyboard.press('Escape');
    await expect(page.getByTestId('item-detail-photo-modal')).toHaveCount(0);
    await expect(page).toHaveURL(new RegExp(`/item/${itemId}$`));

    await page.getByTestId('item-detail-photo-button').click();
    await expect(page.getByTestId('item-detail-photo-modal')).toBeVisible();
    await page.getByTestId('item-detail-photo-modal').click({ position: { x: 8, y: 8 } });
    await expect(page.getByTestId('item-detail-photo-modal')).toHaveCount(0);
    await expect(page).toHaveURL(new RegExp(`/item/${itemId}$`));
  });
});
