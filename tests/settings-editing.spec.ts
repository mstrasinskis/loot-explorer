import { expect, test, type Page } from '@playwright/test';

const PHOTO_BUFFER = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO7+9asAAAAASUVORK5CYII=',
  'base64',
);

const mockGeminiRecognition = async (page: Page, itemName: string) => {
  const mockGeminiText = JSON.stringify({
    items: [
      {
        box_2d: [150, 200, 850, 800],
        name: itemName,
        description: `${itemName} prepared for AI stats verification.`,
        tags: ['apparel', 'travel'],
        color: 'black',
        material: 'synthetic',
        size: 'M',
        weight: 0.95,
        purchasePrice: 79.5,
      },
    ],
  });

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
          totalTokenCount: 15500,
          promptTokenCount: 1000,
          cachedContentTokenCount: 0,
          candidatesTokenCount: 0,
        },
      }),
    });
  });
};

const saveGeminiKey = async (page: Page, model?: string) => {
  await page.getByTestId('settings-link').click();
  await expect(page).toHaveURL(/\/settings$/);
  if (model) {
    await page.getByTestId('settings-model-select').selectOption(model);
  }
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

const getItemStoreCounts = async (page: Page) => (
  page.evaluate(async () => {
    const db = await new Promise<IDBDatabase>((resolve, reject) => {
      const request = indexedDB.open('SaccusDB');
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error ?? new Error('Failed to open IndexedDB.'));
    });

    try {
      return await new Promise<{ items: number; itemPhotos: number }>((resolve, reject) => {
        const transaction = db.transaction(['items', 'itemPhotos'], 'readonly');
        const itemsRequest = transaction.objectStore('items').count();
        const itemPhotosRequest = transaction.objectStore('itemPhotos').count();

        transaction.oncomplete = () => resolve({
          items: itemsRequest.result,
          itemPhotos: itemPhotosRequest.result,
        });
        transaction.onerror = () => reject(transaction.error ?? new Error('Failed to count item stores.'));
      });
    } finally {
      db.close();
    }
  })
);

test.describe('settings editing flow', () => {
  test('shows indexedDB statistics section', async ({ page }) => {
    await page.goto('/');
    await page.getByTestId('settings-link').click();
    await expect(page).toHaveURL(/\/settings$/);

    await expect(page.getByTestId('settings-db-usage-bar')).toBeVisible();
    await expect(page.getByTestId('settings-db-usage-bar')).toHaveAttribute('title', /IndexedDB usage:/);
  });

  test('shows AI statistics block with aggregated totals and averages', async ({ page }) => {
    const recognizedItemName = `AI Stats Item ${Date.now()}`;
    await mockGeminiRecognition(page, recognizedItemName);

    await page.goto('/');
    await saveGeminiKey(page);
    await uploadPhotoViaCameraButton(page);

    await expect(page.getByRole('heading', { name: 'Review Items' })).toBeVisible();
    await page.getByRole('button', { name: /Add 1 Items/i }).click();
    await expect(page).toHaveURL('/');

    await page.getByTestId('settings-link').click();
    await expect(page).toHaveURL(/\/settings$/);

    await expect(page.getByTestId('settings-ai-section')).toBeVisible();
    await expect(page.getByTestId('settings-ai-date-range')).toHaveText(/\d{4}-\d{2}-\d{2} - \d{4}-\d{2}-\d{2}/);
    await expect(page.getByTestId('settings-ai-total-tokens')).toHaveText('15.5K tokens');
    await expect(page.getByTestId('settings-ai-total-cost')).toHaveText('0.0250 ct');
    await expect(page.getByTestId('settings-ai-average-tokens')).toHaveText('15.5K tokens');
    await expect(page.getByTestId('settings-ai-average-cost')).toHaveText('0.0250 ct');
  });

  test('uses selected recognition model rates for AI request cost', async ({ page }) => {
    const recognizedItemName = `AI Model Rate Item ${Date.now()}`;
    await mockGeminiRecognition(page, recognizedItemName);

    await page.goto('/');
    await saveGeminiKey(page, 'gemini-2.5-flash');
    await uploadPhotoViaCameraButton(page);

    await expect(page.getByRole('heading', { name: 'Review Items' })).toBeVisible();
    await page.getByRole('button', { name: /Add 1 Items/i }).click();
    await expect(page).toHaveURL('/');

    await page.getByTestId('settings-link').click();
    await expect(page).toHaveURL(/\/settings$/);

    await expect(page.getByTestId('settings-ai-total-cost')).toHaveText('0.0300 ct');
    await expect(page.getByTestId('settings-ai-average-cost')).toHaveText('0.0300 ct');
  });

  test('updates settings and persists edited values', async ({ page }) => {
    const updatedLanguage = 'lv';
    const updatedModel = 'gemini-3-flash-preview';
    const updatedTheme = 'dark';
    const updatedHomeViewMode = 'compact';
    const updatedSecretKey = `gemini-test-key-${Date.now()}`;

    await page.goto('/');
    await expect(page.getByTestId('home-main-block')).toBeVisible();

    await page.getByTestId('settings-link').click();
    await expect(page).toHaveURL(/\/settings$/);
    await expect(page.getByTestId('settings-form')).toBeVisible();

    await page.getByTestId('settings-language-select').selectOption(updatedLanguage);
    await page.getByTestId('settings-model-select').selectOption(updatedModel);
    await page.getByTestId('settings-theme-select').selectOption(updatedTheme);
    await page.getByTestId('settings-home-view-select').selectOption(updatedHomeViewMode);
    await page.getByTestId('settings-secret-key-input').fill(updatedSecretKey);

    page.once('dialog', dialog => {
      expect(dialog.message()).toBe('Settings saved!');
      dialog.accept();
    });

    await page.getByTestId('settings-save-button').click();
    await expect(page.locator('html')).toHaveClass(/dark/);

    await page.getByTestId('settings-back-home-link').click();
    await expect(page).toHaveURL('/');
    await expect(page.getByTestId('home-main-block')).toBeVisible();

    await page.getByTestId('settings-link').click();
    await expect(page.getByTestId('settings-language-select')).toHaveValue(updatedLanguage);
    await expect(page.getByTestId('settings-model-select')).toHaveValue(updatedModel);
    await expect(page.getByTestId('settings-theme-select')).toHaveValue(updatedTheme);
    await expect(page.getByTestId('settings-home-view-select')).toHaveValue(updatedHomeViewMode);
    await expect(page.getByTestId('settings-secret-key-input')).toHaveValue(updatedSecretKey);
  });

  test('does not preserve unsaved setting changes when user cancels', async ({ page }) => {
    const unsavedLanguage = 'ru';
    const unsavedSecretKey = `unsaved-test-key-${Date.now()}`;

    await page.goto('/');
    await expect(page.getByTestId('home-main-block')).toBeVisible();

    await page.getByTestId('settings-link').click();
    await expect(page).toHaveURL(/\/settings$/);
    await expect(page.getByTestId('settings-form')).toBeVisible();

    await page.getByTestId('settings-language-select').selectOption(unsavedLanguage);
    await page.getByTestId('settings-model-select').selectOption('gemini-2.5-flash');
    await page.getByTestId('settings-theme-select').selectOption('dark');
    await page.getByTestId('settings-home-view-select').selectOption('compact');
    await page.getByTestId('settings-secret-key-input').fill(unsavedSecretKey);

    await page.getByTestId('settings-back-home-link').click();
    await expect(page).toHaveURL('/');
    await expect(page.getByTestId('home-main-block')).toBeVisible();

    await page.getByTestId('settings-link').click();
    await expect(page.getByTestId('settings-language-select')).toHaveValue('en');
    await expect(page.getByTestId('settings-model-select')).toHaveValue('gemini-3.1-flash-lite-preview');
    await expect(page.getByTestId('settings-theme-select')).toHaveValue('system');
    await expect(page.getByTestId('settings-home-view-select')).toHaveValue('standard');
    await expect(page.getByTestId('settings-secret-key-input')).toHaveValue('');
  });

  test('clears item photos together with items from dev tools', async ({ page }) => {
    const recognizedItemName = `Clear Items Photo ${Date.now()}`;
    await mockGeminiRecognition(page, recognizedItemName);

    await page.goto('/');
    await saveGeminiKey(page);
    await uploadPhotoViaCameraButton(page);

    await expect(page.getByRole('heading', { name: 'Review Items' })).toBeVisible();
    await page.getByRole('button', { name: /Add 1 Items/i }).click();
    await expect(page).toHaveURL('/');

    await expect(getItemStoreCounts(page)).resolves.toEqual({
      items: 1,
      itemPhotos: 1,
    });

    await page.getByTestId('settings-link').click();
    await expect(page).toHaveURL(/\/settings$/);
    await page.getByTestId('settings-clear-items-button').click();
    await expect(page.getByTestId('settings-dev-status')).toHaveText('Cleared all items.');

    await expect(getItemStoreCounts(page)).resolves.toEqual({
      items: 0,
      itemPhotos: 0,
    });
  });
});
