import { expect, test } from '@playwright/test';

test.describe('home filters', () => {
  test('does not render the separate filter button or drawer', async ({ page }) => {
    await page.goto('/');

    await expect(page.getByTestId('home-filters-toggle')).toHaveCount(0);
    await expect(page.getByTestId('home-filters-drawer')).toHaveCount(0);
    await expect(page.locator('[aria-controls="home-filters-drawer"]')).toHaveCount(0);
  });
});
