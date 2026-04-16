import { expect, test } from '@playwright/test'
import { createItemManually } from './utils/item-utils'
import { DEFAULT_ITEM_SIZE } from '../src/itemSize'

test.describe('home item filters', () => {
  test('filters by tags/materials/colors/size with AND logic and persists selection', async ({ page }) => {
    const alphaName = `Filter Alpha ${Date.now()}`
    const betaName = `Filter Beta ${Date.now()}`
    const gammaName = `Filter Gamma ${Date.now()}`

    await createItemManually(page, {
      name: alphaName,
      size: DEFAULT_ITEM_SIZE,
      tags: 'travel,work',
      color: 'black',
      material: 'leather',
      purchaseDate: '2026-04-01',
      purchasePrice: '10',
      weight: '0.5',
    })

    await createItemManually(page, {
      name: betaName,
      size: 'S',
      tags: 'sport,outdoor',
      color: 'red',
      material: 'cotton',
      purchaseDate: '2026-04-02',
      purchasePrice: '20',
      weight: '0.6',
    })

    await createItemManually(page, {
      name: gammaName,
      size: 'L',
      tags: 'travel,outdoor',
      color: 'blue',
      material: 'cotton',
      purchaseDate: '2026-04-03',
      purchasePrice: '30',
      weight: '0.7',
    })

    await expect(page.getByTestId('home-filters-toggle')).toBeVisible()
    await expect(page.getByTestId('home-filters-toggle')).toHaveAttribute('aria-expanded', 'false')
    await page.getByTestId('home-filters-toggle').click()
    await expect(page.getByTestId('home-filters-toggle')).toHaveAttribute('aria-expanded', 'true')
    await expect(page.getByTestId('home-filters-section')).toBeVisible()
    await expect(page.getByTestId(/item-name-/).filter({ hasText: alphaName })).toHaveCount(1)
    await expect(page.getByTestId(/item-name-/).filter({ hasText: betaName })).toHaveCount(1)
    await expect(page.getByTestId(/item-name-/).filter({ hasText: gammaName })).toHaveCount(1)

    await page.getByTestId('filter-tag-work').click()
    await page.getByTestId('filter-tag-sport').click()
    await page.getByTestId('filter-tag-outdoor').click()

    await expect(page.getByTestId(/item-name-/).filter({ hasText: alphaName })).toHaveCount(1)
    await expect(page.getByTestId(/item-name-/).filter({ hasText: betaName })).toHaveCount(0)
    await expect(page.getByTestId(/item-name-/).filter({ hasText: gammaName })).toHaveCount(1)

    await page.getByTestId('filter-material-leather').click()
    await expect(page.getByTestId(/item-name-/).filter({ hasText: alphaName })).toHaveCount(0)
    await expect(page.getByTestId(/item-name-/).filter({ hasText: gammaName })).toHaveCount(1)

    await page.getByTestId('filter-color-blue').click()
    await expect(page.getByTestId(/item-name-/).filter({ hasText: gammaName })).toHaveCount(0)
    await expect(page.getByTestId('empty-state')).toBeVisible()
    await page.getByTestId('filter-color-blue').click()
    await expect(page.getByTestId(/item-name-/).filter({ hasText: gammaName })).toHaveCount(1)

    await page.getByTestId('filter-size-l').click()
    await expect(page.getByTestId(/item-name-/).filter({ hasText: gammaName })).toHaveCount(0)
    await expect(page.getByTestId('empty-state')).toBeVisible()

    await page.getByTestId('filter-size-l').click()
    await expect(page.getByTestId(/item-name-/).filter({ hasText: gammaName })).toHaveCount(1)

    await page.getByTestId('home-filters-close').click()
    await expect(page.getByTestId('home-filters-toggle')).toHaveAttribute('aria-expanded', 'false')

    await page.reload()
    await page.getByTestId('home-filters-toggle').click()
    await expect(page.getByTestId('home-filters-section')).toBeVisible()
    await expect(page.getByTestId(/item-name-/).filter({ hasText: alphaName })).toHaveCount(0)
    await expect(page.getByTestId(/item-name-/).filter({ hasText: betaName })).toHaveCount(0)
    await expect(page.getByTestId(/item-name-/).filter({ hasText: gammaName })).toHaveCount(1)
  })
})
