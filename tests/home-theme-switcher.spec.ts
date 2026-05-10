import { expect, test } from '@playwright/test';

test.describe('home theme switcher', () => {
  test('cycles through theme modes and persists the selection', async ({ page }) => {
    await page.emulateMedia({ colorScheme: 'light' });
    await page.goto('/');

    const themeSwitcher = page.getByTestId('home-theme-switcher');

    await expect(themeSwitcher).toHaveText('');
    await expect(themeSwitcher).toHaveAttribute(
      'aria-label',
      'Theme: System. Click to switch theme.',
    );
    await expect(page.locator('html')).not.toHaveClass(/dark/);

    await themeSwitcher.click();
    await expect(themeSwitcher).toHaveAttribute(
      'aria-label',
      'Theme: Light. Click to switch theme.',
    );
    await expect(page.locator('html')).not.toHaveClass(/dark/);

    await themeSwitcher.click();
    await expect(themeSwitcher).toHaveAttribute(
      'aria-label',
      'Theme: Dark. Click to switch theme.',
    );
    await expect(page.locator('html')).toHaveClass(/dark/);

    await page.reload();
    await expect(themeSwitcher).toHaveAttribute(
      'aria-label',
      'Theme: Dark. Click to switch theme.',
    );
    await expect(page.locator('html')).toHaveClass(/dark/);

    await themeSwitcher.click();
    await expect(themeSwitcher).toHaveAttribute(
      'aria-label',
      'Theme: System. Click to switch theme.',
    );
    await expect(page.locator('html')).not.toHaveClass(/dark/);
  });
});
