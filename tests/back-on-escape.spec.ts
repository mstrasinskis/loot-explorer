import { expect, test } from '@playwright/test'
import { createItemManually } from './utils/item-utils'
import { DEFAULT_ITEM_SIZE } from '../src/itemSize'

test.describe('escape back navigation', () => {
  test('returns home from the item detail page when Escape is pressed', async ({ page }) => {
    const item = {
      name: `Escape Detail Item ${Date.now()}`,
      owner: 'me',
      description: 'Used to verify escape back navigation from item details',
      size: DEFAULT_ITEM_SIZE,
      tags: 'travel, escape',
      color: 'blue',
      material: 'cotton',
      purchaseDate: '2026-02-14',
      purchasePrice: '64.90',
      weight: '0.80',
    }

    await createItemManually(page, item)

    await page.getByTestId(/item-name-/).filter({ hasText: item.name }).click()
    await expect(page.getByTestId('item-detail-page')).toBeVisible()

    await page.keyboard.press('Escape')

    await expect(page).toHaveURL('/')
    await expect(page.getByTestId(/item-name-/).filter({ hasText: item.name })).toHaveCount(1)
  })

  test('returns home from the add-item page when Escape is pressed outside form fields', async ({ page }) => {
    await page.goto('/add-item')
    await expect(page.getByTestId('add-item-form')).toBeVisible()

    await page.keyboard.press('Escape')

    await expect(page).toHaveURL('/')
    await expect(page.getByTestId('home-main-block')).toBeVisible()
  })

  test('does not navigate away when Escape is pressed inside an add-item input', async ({ page }) => {
    await page.goto('/add-item')

    const nameInput = page.getByTestId('item-name-input')

    await nameInput.fill('Escape Guard Item')
    await page.keyboard.press('Escape')

    await expect(page).toHaveURL(/\/add-item$/)
    await expect(nameInput).toHaveValue('Escape Guard Item')
  })
})
