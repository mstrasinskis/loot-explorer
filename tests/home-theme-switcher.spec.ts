import { expect, test } from '@playwright/test'

test.describe('home theme switcher', () => {
  test('cycles through theme modes and persists the selection', async ({ page }) => {
    await page.emulateMedia({ colorScheme: 'light' })
    await page.goto('/')

    const themeSwitcher = page.getByTestId('home-theme-switcher')

    await expect(themeSwitcher).toHaveText('System')
    await expect(page.locator('html')).not.toHaveClass(/dark/)

    await themeSwitcher.click()
    await expect(themeSwitcher).toHaveText('Light')
    await expect(page.locator('html')).not.toHaveClass(/dark/)

    await themeSwitcher.click()
    await expect(themeSwitcher).toHaveText('Dark')
    await expect(page.locator('html')).toHaveClass(/dark/)

    await page.reload()
    await expect(themeSwitcher).toHaveText('Dark')
    await expect(page.locator('html')).toHaveClass(/dark/)

    await themeSwitcher.click()
    await expect(themeSwitcher).toHaveText('System')
    await expect(page.locator('html')).not.toHaveClass(/dark/)
  })
})
