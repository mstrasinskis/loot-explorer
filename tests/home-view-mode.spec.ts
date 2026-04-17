import { expect, test, type Page } from '@playwright/test'
import { createItemManually } from './utils/item-utils'
import { DEFAULT_ITEM_SIZE } from '../src/itemSize'

const setHomeViewMode = async (page: Page, viewMode: 'compact' | 'standard' | 'auto') => {
  await page.goto('/')
  await page.getByTestId('settings-link').click()
  await expect(page).toHaveURL(/\/settings$/)
  await page.getByTestId('settings-home-view-select').selectOption(viewMode)

  page.once('dialog', (dialog) => {
    expect(dialog.message()).toBe('Settings saved!')
    dialog.accept()
  })

  await page.getByTestId('settings-save-button').click()
  await page.getByTestId('settings-back-home-link').click()
  await expect(page).toHaveURL('/')
}

test.describe('home item view mode', () => {
  test('renders compact home cards when compact view is selected', async ({ page }) => {
    const itemName = `Compact View Item ${Date.now()}`

    await createItemManually(page, {
      name: itemName,
      size: DEFAULT_ITEM_SIZE,
      tags: 'compact,view',
      color: 'black',
      material: 'metal',
      purchaseDate: '2026-04-17',
      purchasePrice: '42',
      weight: '1.1',
      description: 'This description should be hidden in compact mode.',
    })

    await setHomeViewMode(page, 'compact')

    await expect(page.getByTestId('home-item-list')).toHaveAttribute('data-home-view-mode', 'compact')
    await expect(page.getByTestId(/item-name-/).filter({ hasText: itemName })).toHaveCount(1)
    await expect(page.getByTestId(/item-color-/)).toHaveCount(1)
    await expect(page.locator('[data-test-id^="item-description-"]')).toHaveCount(0)
    await expect(page.locator('[data-test-id^="item-size-"]')).toHaveCount(0)
    await expect(page.locator('[data-test-id^="item-weight-"]')).toHaveCount(0)
    await expect(page.locator('[data-test-id^="item-price-"]')).toHaveCount(0)
    await expect(page.locator('[data-test-id^="item-monthly-cost-"]')).toHaveCount(0)
  })

  test('auto home cards switch between compact and standard based on viewport width', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 })
    await setHomeViewMode(page, 'auto')

    const itemName = `Auto View Item ${Date.now()}`

    await createItemManually(page, {
      name: itemName,
      size: DEFAULT_ITEM_SIZE,
      tags: 'auto,view',
      color: 'blue',
      material: 'synthetic',
      purchaseDate: '2026-04-17',
      purchasePrice: '55',
      weight: '0.8',
      description: 'This description is visible only in standard view.',
      expectedHomeViewMode: 'compact',
    })

    await expect(page.getByTestId('home-item-list')).toHaveAttribute('data-home-view-mode', 'compact')
    await expect(page.locator('[data-test-id^="item-description-"]')).toHaveCount(0)
    await expect(page.locator('[data-test-id^="item-size-"]')).toHaveCount(0)
    await expect(page.locator('[data-test-id^="item-weight-"]')).toHaveCount(0)
    await expect(page.locator('[data-test-id^="item-price-"]')).toHaveCount(0)
    await expect(page.locator('[data-test-id^="item-monthly-cost-"]')).toHaveCount(0)

    await page.setViewportSize({ width: 1440, height: 900 })
    await expect(page.getByTestId('home-item-list')).toHaveAttribute('data-home-view-mode', 'standard')
    await expect(page.getByTestId(/item-name-/).filter({ hasText: itemName })).toHaveCount(1)
    await expect(page.locator('[data-test-id^="item-description-"]')).toHaveCount(1)
    await expect(page.locator('[data-test-id^="item-size-"]')).toHaveCount(1)
    await expect(page.locator('[data-test-id^="item-weight-"]')).toHaveCount(1)
    await expect(page.locator('[data-test-id^="item-price-"]')).toHaveCount(1)
    await expect(page.locator('[data-test-id^="item-monthly-cost-"]')).toHaveCount(1)
  })
})
