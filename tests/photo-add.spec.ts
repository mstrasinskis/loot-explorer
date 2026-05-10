import { expect, test, type Page } from '@playwright/test';
import { getAnnualUsageFrequencyLabel } from '../src/annualUsageFrequency';
import { createItemManually } from './utils/item-utils';
import { DEFAULT_ITEM_SIZE, getItemSizeDisplayName } from '../src/itemSize';
import {
  getOwnedForPresetForPurchaseDate,
  getOwnedForPresetFriendlyLabel,
  getPurchaseDateTimestampForOwnedForPreset,
  OWNED_FOR_PRESET_DEFINITIONS,
  type OwnedForPreset,
} from '../src/itemPurchaseDate';
import {
  getTodayDateInputValue,
  parseDateInputValue,
  toDateInputValue,
} from '../src/utils/dateInputUtils';
import { getStoredItemById } from './utils/db-utils';
import { expectSelectValue, selectOptionByTestId } from './utils/select-utils';
import { setSliderIndexByTestId } from './utils/slider-utils';

const PHOTO_BUFFER = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO7+9asAAAAASUVORK5CYII=',
  'base64',
);

type MockDetectedItem = {
  box_2d: [number, number, number, number];
  name: string;
  description?: string;
  tags: string[];
  color: string;
  material: string;
  size?: string;
  weight: number;
  purchasePrice: number;
};

const setOwnedForPreset = async (page: Page, testId: string, preset: OwnedForPreset) => {
  const presetIndex = OWNED_FOR_PRESET_DEFINITIONS.findIndex(
    (presetDefinition) => presetDefinition.value === preset,
  );
  if (presetIndex < 0) {
    throw new Error(`Unknown owned-for preset: ${preset}`);
  }

  await setSliderIndexByTestId(page, testId, presetIndex, OWNED_FOR_PRESET_DEFINITIONS.length);
};

const createMockGeminiApiBody = (
  responseText: string,
  overrides: Record<string, unknown> = {},
) => ({
  candidates: [
    {
      content: {
        role: 'model',
        parts: [{ text: responseText }],
      },
      finishReason: 'STOP',
      index: 0,
    },
  ],
  usageMetadata: {
    totalTokenCount: 123,
    promptTokenCount: 1000,
    cachedContentTokenCount: 0,
    candidatesTokenCount: 0,
  },
  ...overrides,
});

const mockGeminiApiResponse = async (page: Page, responseBody: Record<string, unknown>) => {
  await page.route('**/generativelanguage.googleapis.com/**', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(responseBody),
    });
  });
};

const mockGeminiResponse = async (page: Page, items: MockDetectedItem[]) => {
  const normalizedItems = items.map((item) => ({
    ...item,
    description: item.description ?? `${item.name} ready for inventory review.`,
    size: item.size ?? DEFAULT_ITEM_SIZE,
  }));

  await mockGeminiApiResponse(
    page,
    createMockGeminiApiBody(JSON.stringify({ items: normalizedItems })),
  );
};

const mockGeminiSafetyBlockedResponse = async (page: Page) => {
  await mockGeminiApiResponse(page, {
    candidates: [],
    promptFeedback: {
      blockReason: 'SAFETY',
    },
    usageMetadata: {
      totalTokenCount: 0,
      promptTokenCount: 1000,
      cachedContentTokenCount: 0,
      candidatesTokenCount: 0,
    },
  });
};

const saveGeminiKey = async (page: Page) => {
  await page.getByTestId('settings-link').click();
  await expect(page).toHaveURL(/\/settings$/);
  await page.getByTestId('settings-secret-key-input').fill(`mock-gemini-key-${Date.now()}`);
  await page.getByTestId('settings-save-button').click();
  await page.getByTestId('app-dialog-confirm-button').click();
  await page.getByTestId('settings-back-home-link').click();
  await expect(page).toHaveURL('/');
};

const uploadPhotoViaCameraButton = async (page: Page) => {
  await page.getByTestId('home-add-menu-button').click();
  const [fileChooser] = await Promise.all([
    page.waitForEvent('filechooser'),
    page.getByTestId('add-by-photo-button').click(),
  ]);

  await fileChooser.setFiles({
    name: 'photo-test.png',
    mimeType: 'image/png',
    buffer: PHOTO_BUFFER,
  });
};

test.describe('photo add flow', () => {
  test('disables photo capture on the home page when offline', async ({ page }) => {
    await page.goto('/');
    await page.context().setOffline(true);

    await page.getByTestId('home-add-menu-button').click();
    await expect(page.getByTestId('add-by-photo-button')).toBeDisabled();
    await expect(page).toHaveURL('/');
  });

  test('adds an item by photo using AI recognition result', async ({ page }) => {
    const recognizedItemName = `Photo Flow Backpack ${Date.now()}`;
    await mockGeminiResponse(page, [
      {
        box_2d: [150, 200, 850, 800],
        name: recognizedItemName,
        description: 'A black synthetic backpack suited for short trips.',
        tags: ['apparel', 'travel'],
        color: 'black',
        material: 'synthetic',
        size: 'L',
        weight: 0.95,
        purchasePrice: 79.5,
      },
    ]);

    await page.goto('/');
    await saveGeminiKey(page);
    await uploadPhotoViaCameraButton(page);

    await expect(page.getByRole('heading', { name: 'Review Items' })).toBeVisible();
    await expect(page.getByText(recognizedItemName)).toBeVisible();
    await expect(page.getByTestId('capture-total-cost')).toHaveText('Price: 0.0250 ct');
    await expect(page.getByTestId('capture-photo-overlay')).toBeVisible();
    await expect(page.getByTestId('capture-photo-overlay-item-1')).toBeVisible();
    await expect(page.getByTestId('capture-item-index-1')).toBeVisible();
    await expect(page.getByTestId('capture-photo-overlay-number-1')).toHaveCSS(
      'background-color',
      'rgb(15, 23, 42)',
    );
    await expect(page.getByTestId('capture-item-index-1')).toHaveCSS(
      'background-color',
      'rgb(15, 23, 42)',
    );

    await expect(page.getByTestId('capture-item-price-input-1')).toHaveValue('79.5');
    await expectSelectValue(page, 'capture-item-annual-usage-frequency-1-select', '487');
    await expect(page.getByTestId('capture-item-1-purchase-date-mode-owned-for')).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await expect(page.getByTestId('capture-item-1-purchase-date-owned-for-label')).toHaveText(
      'Brand New',
    );
    await setOwnedForPreset(page, 'capture-item-1-purchase-date-owned-for-slider', '1m');
    await expect(page.getByTestId('capture-item-1-purchase-date-owned-for-label')).toHaveText(
      'A month or so',
    );
    await page.getByTestId('capture-item-1-purchase-date-mode-date').click();
    await expect(page.getByTestId('capture-item-1-purchase-date-input')).toHaveAttribute(
      'max',
      getTodayDateInputValue(),
    );
    await page.getByTestId('capture-item-price-input-1').fill('88.88');
    await selectOptionByTestId(page, 'capture-item-annual-usage-frequency-1-select', '7');
    await page.getByTestId('capture-item-1-purchase-date-input').fill('2026-04-10');
    await expect(page.getByTestId('capture-item-price-input-1')).toHaveValue('88.88');
    await expectSelectValue(page, 'capture-item-annual-usage-frequency-1-select', '7');
    await expect(page.getByTestId('capture-item-1-purchase-date-input')).toHaveValue('2026-04-10');

    await page.getByTestId('capture-photo-overlay-number-1').click();
    await expect(page.getByTestId('capture-item-price-input-1')).toHaveCount(0);
    await expect(page.getByTestId('capture-item-annual-usage-frequency-1-select')).toHaveCount(0);
    await expect(page.getByTestId('capture-item-1-purchase-date-input')).toHaveCount(0);
    await page.getByTestId('capture-photo-overlay-number-1').click();
    await expect(page.getByTestId('capture-item-price-input-1')).toHaveValue('88.88');
    await expectSelectValue(page, 'capture-item-annual-usage-frequency-1-select', '7');
    await expect(page.getByTestId('capture-item-1-purchase-date-mode-date')).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await expect(page.getByTestId('capture-item-1-purchase-date-input')).toHaveValue('2026-04-10');

    await page.getByRole('heading', { name: recognizedItemName }).first().click();
    await expect(page.getByTestId('capture-item-edit-form')).toBeVisible();
    await expect(page.getByTestId('capture-item-edit-save-button')).toBeDisabled();
    await expect(page.getByTestId('capture-item-edit-price-input')).toHaveValue('88.88');
    await selectOptionByTestId(page, 'capture-item-edit-tab-select', 'usage');
    await expect(page.getByTestId('capture-item-edit-annual-usage-frequency-label')).toHaveText(
      getAnnualUsageFrequencyLabel(7),
    );
    await selectOptionByTestId(page, 'capture-item-edit-tab-select', 'details');
    await expect(page.getByTestId('capture-item-edit-purchase-date-input')).toHaveValue(
      '2026-04-10',
    );
    await expect(page.getByTestId('capture-item-edit-purchase-date-input')).toHaveAttribute(
      'max',
      getTodayDateInputValue(),
    );
    await page.getByTestId('capture-item-edit-price-input').fill('91.11');
    await page.getByTestId('capture-item-edit-purchase-date-mode-owned-for').click();
    await expect(page.getByTestId('capture-item-edit-purchase-date-owned-for-label')).toHaveText(
      getOwnedForPresetFriendlyLabel(
        getOwnedForPresetForPurchaseDate(parseDateInputValue('2026-04-10')),
      ),
    );
    await setOwnedForPreset(page, 'capture-item-edit-purchase-date-owned-for-slider', '1y');
    await expect(page.getByTestId('capture-item-edit-purchase-date-owned-for-label')).toHaveText(
      'About a year',
    );
    await expect(page.getByTestId('capture-item-edit-save-button')).toBeEnabled();
    await page.getByTestId('capture-item-edit-save-button').click();
    await expect(page.getByTestId('capture-item-edit-form')).toHaveCount(0);

    await page.getByRole('button', { name: 'IGNORE' }).first().click();
    await expect(page.getByRole('button', { name: 'KEEP' }).first()).toBeVisible();
    await page.getByRole('button', { name: 'KEEP' }).first().click();
    await expect(page.getByRole('button', { name: 'IGNORE' }).first()).toBeVisible();

    await page.getByRole('heading', { name: recognizedItemName }).first().click();
    await expect(page.getByTestId('capture-item-edit-form')).toBeVisible();
    await expect(page.getByTestId('capture-item-edit-price-input')).toHaveValue('91.11');
    await expect(
      page.getByTestId('capture-item-edit-purchase-date-mode-owned-for'),
    ).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('capture-item-edit-purchase-date-owned-for-label')).toHaveText(
      'About a year',
    );
    await page.getByTestId('capture-item-edit-present-toggle').click();
    await expect(page.getByTestId('capture-item-edit-present-label')).toHaveText('Present');
    await expect(page.getByTestId('capture-item-edit-price-input')).toHaveCount(0);
    await expect(page.getByTestId('capture-item-edit-save-button')).toBeEnabled();
    await page.getByTestId('capture-item-edit-save-button').click();
    await expect(page.getByTestId('capture-item-edit-form')).toHaveCount(0);

    await page.getByRole('button', { name: /Add 1 Items/i }).click();

    await expect(page).toHaveURL('/');
    const createdItem = page.getByTestId(/item-name-/).filter({ hasText: recognizedItemName });
    await expect(createdItem).toHaveCount(1);
    const itemTestId = await createdItem.first().getAttribute('data-test-id');
    const itemId = itemTestId?.replace('item-name-', '');
    if (!itemId) {
      throw new Error('Could not resolve created item id from home card.');
    }

    await expect(page.getByTestId(`item-color-${itemId}`)).toHaveAttribute('aria-label', 'black');
    await expect(page.getByTestId(`item-size-${itemId}`)).toHaveText(getItemSizeDisplayName('L'));
    await expect(page.getByTestId(`item-weight-${itemId}`)).toHaveText('0.95 kg');
    await expect(page.getByTestId(`item-price-${itemId}`)).toHaveText('Present');
    await expect(page.getByTestId(`item-annual-usage-frequency-${itemId}`)).toHaveText(
      getAnnualUsageFrequencyLabel(7),
    );
    await expect(page.getByTestId(`item-present-badge-${itemId}`)).toBeVisible();

    const storedItem = await getStoredItemById(page, itemId);
    const expectedPurchaseDate = parseDateInputValue(
      toDateInputValue(getPurchaseDateTimestampForOwnedForPreset('1y')),
    );
    expect(storedItem?.purchaseDateInput).toBe('owned-for');
    expect(storedItem?.purchaseDate).toBe(expectedPurchaseDate);
    expect(storedItem?.annualUsageFrequency).toBe(7);
    expect(storedItem?.detected).toEqual({
      name: recognizedItemName,
      owner: 'me',
      description: 'A black synthetic backpack suited for short trips.',
      size: 'L',
      tags: ['apparel', 'travel'],
      color: 'black',
      material: 'synthetic',
      weight: 0.95,
    });
  });

  test('shows very similar existing items below a detected item to warn about duplicates', async ({
    page,
  }) => {
    const existingItemName = `Duplicate Warning Backpack ${Date.now()}`;

    await createItemManually(page, {
      name: existingItemName,
      owner: 'me',
      description: 'A black synthetic backpack suited for short trips.',
      size: 'L',
      tags: 'apparel, travel',
      color: 'black',
      material: 'synthetic',
      purchaseDate: '2026-01-10',
      purchasePrice: '79.50',
      weight: '0.95',
    });

    await mockGeminiResponse(page, [
      {
        box_2d: [150, 200, 850, 800],
        name: existingItemName,
        description: 'A black synthetic backpack suited for short trips.',
        tags: ['apparel', 'travel'],
        color: 'black',
        material: 'synthetic',
        size: 'L',
        weight: 0.95,
        purchasePrice: 79.5,
      },
    ]);

    await page.goto('/');
    await saveGeminiKey(page);
    await uploadPhotoViaCameraButton(page);

    await expect(page.getByRole('heading', { name: 'Review Items' })).toBeVisible();
    await expect(page.getByTestId('capture-item-similar-list-1')).toBeVisible();
    await expect(page.getByTestId('capture-item-similar-row-1-1')).toBeVisible();
    await expect(page.getByTestId('capture-item-similar-name-1-1')).toHaveText(existingItemName);
  });

  test('shows a safety error when Gemini blocks a sensitive photo', async ({ page }) => {
    await mockGeminiSafetyBlockedResponse(page);

    await page.goto('/');
    await saveGeminiKey(page);
    await uploadPhotoViaCameraButton(page);

    await expect(page.getByRole('heading', { name: 'Review Items' })).toBeVisible();
    await expect(page.getByTestId('capture-analysis-error')).toContainText(
      'This photo includes sensitive content or personal information.',
    );
    await expect(page.getByRole('button', { name: /Add 0 Items/i })).toBeDisabled();
    await expect(page.getByTestId('capture-total-cost')).toHaveText('Price: 0.0000 ct');
  });

  test('rejects malformed Gemini detections before showing any items', async ({ page }) => {
    await mockGeminiApiResponse(
      page,
      createMockGeminiApiBody(
        JSON.stringify({
          items: [
            {
              box_2d: [400, 400, 200, 650],
              name: 'Malformed Item',
              description: 'This response should be rejected by validation.',
              tags: ['electronics', 'travel'],
              color: 'black',
              material: 'synthetic',
              size: 'M',
              weight: 0.5,
              purchasePrice: 75,
            },
          ],
        }),
      ),
    );

    await page.goto('/');
    await saveGeminiKey(page);
    await uploadPhotoViaCameraButton(page);

    await expect(page.getByTestId('capture-analysis-error')).toContainText(
      'Photo analysis returned an invalid result.',
    );
    await expect(page.getByText('Malformed Item')).toHaveCount(0);
    await expect(page.getByRole('button', { name: /Add 0 Items/i })).toBeDisabled();
  });

  test('numbers duplicate recognized names and continues from existing indexedDB names case-insensitively', async ({
    page,
  }) => {
    await createItemManually(page, {
      name: 'LAPTOP',
      size: DEFAULT_ITEM_SIZE,
      tags: 'electronics, computer',
      color: 'gray',
      material: 'metal',
      purchaseDate: '2026-01-10',
      purchasePrice: '1200',
      weight: '1.4',
    });

    await mockGeminiResponse(page, [
      {
        box_2d: [100, 100, 450, 450],
        name: 'Laptop',
        description: 'A black metal laptop used for travel and work.',
        tags: ['electronics', 'computer'],
        color: 'black',
        material: 'metal',
        size: DEFAULT_ITEM_SIZE,
        weight: 1.3,
        purchasePrice: 999,
      },
      {
        box_2d: [500, 500, 900, 900],
        name: 'laptop',
        description: 'A silver metal laptop stored near the first one.',
        tags: ['electronics', 'computer'],
        color: 'silver',
        material: 'metal',
        size: DEFAULT_ITEM_SIZE,
        weight: 1.2,
        purchasePrice: 899,
      },
    ]);

    await page.goto('/');
    await saveGeminiKey(page);
    await uploadPhotoViaCameraButton(page);

    await expect(page.getByRole('heading', { name: 'Review Items' })).toBeVisible();
    await expect(page.getByText('Laptop 2')).toBeVisible();
    await expect(page.getByText('Laptop 3')).toBeVisible();
    await expect(page.getByTestId('capture-photo-overlay-item-1')).toBeVisible();
    await expect(page.getByTestId('capture-photo-overlay-item-2')).toBeVisible();
    await expect(page.getByTestId('capture-item-index-1')).toBeVisible();
    await expect(page.getByTestId('capture-item-index-2')).toBeVisible();
    await expect(page.getByTestId('capture-photo-overlay-number-1')).toHaveCSS(
      'background-color',
      'rgb(15, 23, 42)',
    );
    await expect(page.getByTestId('capture-photo-overlay-number-2')).toHaveCSS(
      'background-color',
      'rgb(203, 213, 225)',
    );
    await expect(page.getByTestId('capture-item-index-1')).toHaveCSS(
      'background-color',
      'rgb(15, 23, 42)',
    );
    await expect(page.getByTestId('capture-item-index-2')).toHaveCSS(
      'background-color',
      'rgb(203, 213, 225)',
    );

    await page.getByRole('button', { name: /Add 2 Items/i }).click();
    await expect(page).toHaveURL('/');

    const savedNames = (await page.getByTestId(/item-name-/).allTextContents()).map((name) =>
      name.trim(),
    );
    expect(savedNames.filter((name) => name === 'LAPTOP')).toHaveLength(1);
    expect(savedNames.filter((name) => name === 'Laptop 2')).toHaveLength(1);
    expect(savedNames.filter((name) => name === 'Laptop 3')).toHaveLength(1);
  });
});
