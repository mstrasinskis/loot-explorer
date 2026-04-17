import { expect, test, type Page } from '@playwright/test';
import { createItemManually } from './utils/item-utils';
import { DEFAULT_ITEM_SIZE, getItemSizeDisplayName } from '../src/itemSize';

const PHOTO_BUFFER = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO7+9asAAAAASUVORK5CYII=',
  'base64',
);

type MockDetectedItem = {
  box_2d: [number, number, number, number];
  name: string;
  tags: string[];
  color: string;
  material: string;
  size?: string;
  weight: number;
  purchasePrice: number;
};

const mockGeminiResponse = async (page: Page, items: MockDetectedItem[]) => {
  const mockGeminiText = JSON.stringify({ items });

  await page.route('**/generativelanguage.googleapis.com/**', async route => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        candidates: [
          {
            content: {
              role: 'model',
              parts: [{ text: mockGeminiText }],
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
      }),
    });
  });
};

const saveGeminiKey = async (page: Page) => {
  await page.getByTestId('settings-link').click();
  await expect(page).toHaveURL(/\/settings$/);
  await page.getByTestId('settings-secret-key-input').fill(`mock-gemini-key-${Date.now()}`);
  page.once('dialog', dialog => dialog.accept());
  await page.getByTestId('settings-save-button').click();
  await page.getByTestId('settings-back-home-link').click();
  await expect(page).toHaveURL('/');
};

const uploadPhotoViaCameraButton = async (page: Page) => {
  const [fileChooser] = await Promise.all([
    page.waitForEvent('filechooser'),
    page.getByRole('button', { name: /Add by Photo/i }).click(),
  ]);

  await fileChooser.setFiles({
    name: 'photo-test.png',
    mimeType: 'image/png',
    buffer: PHOTO_BUFFER,
  });
};

test.describe('photo add flow', () => {
  test('shows an offline recovery message when photo analysis cannot run', async ({ page }) => {
    await page.goto('/');
    await page.context().setOffline(true);

    await uploadPhotoViaCameraButton(page);

    await expect(page.getByTestId('offline-banner')).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Review Items' })).toBeVisible();
    await expect(page.getByTestId('capture-analysis-error')).toContainText(
      'You are offline. Saved items remain available, but photo analysis needs an internet connection.',
    );
    await expect(page.getByTestId('capture-retry-analysis-button')).toBeVisible();
    await expect(page.getByRole('button', { name: /Add 0 Items/i })).toBeDisabled();
  });

  test('adds an item by photo using AI recognition result', async ({ page }) => {
    const recognizedItemName = `Photo Flow Backpack ${Date.now()}`;
    await mockGeminiResponse(page, [
      {
        box_2d: [150, 200, 850, 800],
        name: recognizedItemName,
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
    await expect(page.getByTestId('capture-photo-overlay-number-1')).toHaveCSS('background-color', 'rgb(15, 23, 42)');
    await expect(page.getByTestId('capture-item-index-1')).toHaveCSS('background-color', 'rgb(15, 23, 42)');

    await expect(page.getByTestId('capture-item-price-input-1')).toHaveValue('79.5');
    await expect(page.getByTestId('capture-item-purchase-date-input-1')).toHaveValue(/\d{4}-\d{2}-\d{2}/);
    await page.getByTestId('capture-item-price-input-1').fill('88.88');
    await page.getByTestId('capture-item-purchase-date-input-1').fill('2026-04-10');
    await expect(page.getByTestId('capture-item-price-input-1')).toHaveValue('88.88');
    await expect(page.getByTestId('capture-item-purchase-date-input-1')).toHaveValue('2026-04-10');

    await page.getByTestId('capture-photo-overlay-number-1').click();
    await expect(page.getByTestId('capture-item-price-input-1')).toHaveCount(0);
    await expect(page.getByTestId('capture-item-purchase-date-input-1')).toHaveCount(0);
    await page.getByTestId('capture-photo-overlay-number-1').click();
    await expect(page.getByTestId('capture-item-price-input-1')).toHaveValue('88.88');
    await expect(page.getByTestId('capture-item-purchase-date-input-1')).toHaveValue('2026-04-10');

    await page.getByRole('heading', { name: recognizedItemName }).first().click();
    await expect(page.getByTestId('capture-item-edit-form')).toBeVisible();
    await expect(page.getByTestId('capture-item-edit-save-button')).toBeDisabled();
    await expect(page.getByTestId('capture-item-edit-price-input')).toHaveValue('88.88');
    await expect(page.getByTestId('capture-item-edit-purchase-date-input')).toHaveValue('2026-04-10');
    await page.getByTestId('capture-item-edit-price-input').fill('91.11');
    await page.getByTestId('capture-item-edit-purchase-date-input').fill('2026-04-11');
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
    await expect(page.getByTestId('capture-item-edit-purchase-date-input')).toHaveValue('2026-04-11');
    await page.getByTestId('capture-item-edit-back-link').click();
    await expect(page.getByTestId('capture-item-edit-form')).toHaveCount(0);

    await page.getByRole('button', { name: /Add 1 Items/i }).click();

    await expect(page).toHaveURL('/');
    await expect(page.getByTestId(/item-name-/).filter({ hasText: recognizedItemName })).toHaveCount(1);
    await expect(page.getByTestId(/item-color-/).filter({ hasText: 'black' })).toHaveCount(1);
    await expect(page.getByTestId(/item-size-/).filter({ hasText: getItemSizeDisplayName('L') })).toHaveCount(1);
    await expect(page.getByTestId(/item-price-/).filter({ hasText: '$91.11' })).toHaveCount(1);
    await expect(page.getByTestId(/item-weight-/).filter({ hasText: '0.95 kg' })).toHaveCount(1);
  });

  test('numbers duplicate recognized names and continues from existing indexedDB names case-insensitively', async ({ page }) => {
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
    await expect(page.getByTestId('capture-photo-overlay-number-1')).toHaveCSS('background-color', 'rgb(15, 23, 42)');
    await expect(page.getByTestId('capture-photo-overlay-number-2')).toHaveCSS('background-color', 'rgb(203, 213, 225)');
    await expect(page.getByTestId('capture-item-index-1')).toHaveCSS('background-color', 'rgb(15, 23, 42)');
    await expect(page.getByTestId('capture-item-index-2')).toHaveCSS('background-color', 'rgb(203, 213, 225)');

    await page.getByRole('button', { name: /Add 2 Items/i }).click();
    await expect(page).toHaveURL('/');

    const savedNames = (await page.getByTestId(/item-name-/).allTextContents()).map(name => name.trim());
    expect(savedNames.filter(name => name === 'LAPTOP')).toHaveLength(1);
    expect(savedNames.filter(name => name === 'Laptop 2')).toHaveLength(1);
    expect(savedNames.filter(name => name === 'Laptop 3')).toHaveLength(1);
  });
});
