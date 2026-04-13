import { expect, test } from '@playwright/test';

test.describe('photo add flow', () => {
  test('adds an item by photo using AI recognition result', async ({ page }) => {
    const recognizedItemName = `Photo Flow Backpack ${Date.now()}`;
    const mockGeminiText = JSON.stringify({
      items: [
        {
          box_2d: [150, 200, 850, 800],
          name: recognizedItemName,
          tags: ['apparel', 'travel'],
          color: 'black',
          material: 'synthetic',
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
            totalTokenCount: 123,
          },
        }),
      });
    });

    await page.goto('/');

    await page.getByTestId('settings-link').click();
    await expect(page).toHaveURL(/\/settings$/);
    await page.getByTestId('settings-secret-key-input').fill(`mock-gemini-key-${Date.now()}`);
    page.once('dialog', dialog => dialog.accept());
    await page.getByTestId('settings-save-button').click();
    await page.getByTestId('settings-back-home-link').click();
    await expect(page).toHaveURL('/');

    const [fileChooser] = await Promise.all([
      page.waitForEvent('filechooser'),
      page.getByRole('button', { name: /Add by new photo/i }).click(),
    ]);

    await fileChooser.setFiles({
      name: 'photo-test.png',
      mimeType: 'image/png',
      buffer: Buffer.from(
        'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO7+9asAAAAASUVORK5CYII=',
        'base64',
      ),
    });

    await expect(page.getByRole('heading', { name: 'Review Items' })).toBeVisible();
    await expect(page.getByText(recognizedItemName)).toBeVisible();

    await page.getByRole('button', { name: /Save 1 Items/i }).click();

    await expect(page).toHaveURL('/');
    await expect(page.getByTestId(/item-name-/).filter({ hasText: recognizedItemName })).toHaveCount(1);
    await expect(page.getByTestId(/item-color-/).filter({ hasText: 'black' })).toHaveCount(1);
    await expect(page.getByTestId(/item-price-/).filter({ hasText: '$79.50' })).toHaveCount(1);
    await expect(page.getByTestId(/item-weight-/).filter({ hasText: '0.95 kg' })).toHaveCount(1);
  });
});
