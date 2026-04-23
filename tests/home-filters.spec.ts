import { expect, test, type Page } from '@playwright/test'
import { createItemManually } from './utils/item-utils'
import { DEFAULT_ITEM_SIZE } from '../src/itemSize'

const expectFilterCount = async (
  page: Page,
  testId: string,
  count: number,
) => {
  await expect(page.getByTestId(testId)).toContainText(String(count))
}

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

    const filterToggle = page.getByTestId('home-filters-toggle')
    const searchInput = page.getByTestId('home-search-input')

    await expect(page.getByTestId('home-filters-section')).toBeVisible()
    await expect(filterToggle).toHaveText('')
    await expect(filterToggle).toHaveAttribute('data-filters-active', 'false')
    await expect(filterToggle).toHaveAttribute('aria-expanded', 'false')
    await expect(filterToggle).toHaveAttribute('title', 'Filters')
    await expect(page.getByTestId('filters-summary')).toHaveText('All stuff 3/3')

    const searchBounds = await searchInput.boundingBox()
    const filterBounds = await filterToggle.boundingBox()
    expect(searchBounds).not.toBeNull()
    expect(filterBounds).not.toBeNull()
    expect(Math.abs((searchBounds?.y ?? 0) - (filterBounds?.y ?? 0))).toBeLessThan(8)

    await filterToggle.click()
    await expect(filterToggle).toHaveAttribute('aria-expanded', 'true')
    await expect(page.getByTestId('home-filters-drawer')).toBeVisible()
    await expect(page.getByTestId('home-filters-reset')).toBeDisabled()
    await expectFilterCount(page, 'filter-tag-travel', 2)
    await expectFilterCount(page, 'filter-tag-work', 1)
    await expectFilterCount(page, 'filter-tag-sport', 1)
    await expectFilterCount(page, 'filter-tag-outdoor', 2)
    await expectFilterCount(page, 'filter-material-leather', 1)
    await expectFilterCount(page, 'filter-material-cotton', 2)
    await expect(page.getByTestId(/item-name-/).filter({ hasText: alphaName })).toHaveCount(1)
    await expect(page.getByTestId(/item-name-/).filter({ hasText: betaName })).toHaveCount(1)
    await expect(page.getByTestId(/item-name-/).filter({ hasText: gammaName })).toHaveCount(1)

    await page.getByTestId('filter-tag-work').click()
    await page.getByTestId('filter-tag-sport').click()
    await page.getByTestId('filter-tag-outdoor').click()
    await expect(page.getByTestId('home-filters-reset')).toBeEnabled()
    await expect(filterToggle).toHaveAttribute('data-filters-active', 'true')
    await expect(filterToggle).toHaveClass(/text-blue-700/)

    await expect(page.getByTestId(/item-name-/).filter({ hasText: alphaName })).toHaveCount(1)
    await expect(page.getByTestId(/item-name-/).filter({ hasText: betaName })).toHaveCount(0)
    await expect(page.getByTestId(/item-name-/).filter({ hasText: gammaName })).toHaveCount(1)
    await expectFilterCount(page, 'filter-tag-travel', 2)
    await expectFilterCount(page, 'filter-tag-work', 1)
    await expectFilterCount(page, 'filter-tag-sport', 0)
    await expectFilterCount(page, 'filter-tag-outdoor', 1)
    await expectFilterCount(page, 'filter-material-leather', 1)
    await expectFilterCount(page, 'filter-material-cotton', 1)

    await page.getByTestId('filter-material-leather').click()
    await expect(page.getByTestId(/item-name-/).filter({ hasText: alphaName })).toHaveCount(0)
    await expect(page.getByTestId(/item-name-/).filter({ hasText: gammaName })).toHaveCount(1)
    await expectFilterCount(page, 'filter-tag-travel', 1)
    await expectFilterCount(page, 'filter-tag-work', 0)
    await expectFilterCount(page, 'filter-material-leather', 0)
    await expectFilterCount(page, 'filter-material-cotton', 1)
    await expectFilterCount(page, 'filter-color-blue', 1)
    await expectFilterCount(page, 'filter-color-black', 0)

    await page.getByTestId('filter-color-blue').click()
    await expect(page.getByTestId(/item-name-/).filter({ hasText: gammaName })).toHaveCount(0)
    await expect(page.getByTestId('empty-state')).toBeVisible()
    await expect(page.getByTestId('filters-summary')).toHaveText('Nothing 0/3')
    await expectFilterCount(page, 'filter-tag-travel', 0)
    await expectFilterCount(page, 'filter-material-cotton', 0)
    await expectFilterCount(page, 'filter-color-blue', 0)
    await expectFilterCount(page, 'filter-size-l', 0)
    await page.getByTestId('filter-color-blue').click()
    await expect(page.getByTestId(/item-name-/).filter({ hasText: gammaName })).toHaveCount(1)
    await expectFilterCount(page, 'filter-tag-travel', 1)
    await expectFilterCount(page, 'filter-material-cotton', 1)

    await page.getByTestId('filter-size-l').click()
    await expect(page.getByTestId(/item-name-/).filter({ hasText: gammaName })).toHaveCount(0)
    await expect(page.getByTestId('empty-state')).toBeVisible()
    await expectFilterCount(page, 'filter-size-l', 0)

    await page.getByTestId('filter-size-l').click()
    await expect(page.getByTestId(/item-name-/).filter({ hasText: gammaName })).toHaveCount(1)

    await page.getByTestId('home-filters-reset').click()
    await expect(page.getByTestId('home-filters-reset')).toBeDisabled()
    await expect(filterToggle).toHaveAttribute('data-filters-active', 'false')
    await expect(page.getByTestId(/item-name-/).filter({ hasText: alphaName })).toHaveCount(1)
    await expect(page.getByTestId(/item-name-/).filter({ hasText: betaName })).toHaveCount(1)
    await expect(page.getByTestId(/item-name-/).filter({ hasText: gammaName })).toHaveCount(1)
    await expect(page.getByTestId('filters-summary')).toHaveText('All stuff 3/3')

    await page.reload()
    await expect(page.getByTestId('home-filters-section')).toBeVisible()
    await expect(filterToggle).toHaveAttribute('aria-expanded', 'false')
    await expect(filterToggle).toHaveAttribute('data-filters-active', 'false')
    await expect(page.getByTestId(/item-name-/).filter({ hasText: alphaName })).toHaveCount(1)
    await expect(page.getByTestId(/item-name-/).filter({ hasText: betaName })).toHaveCount(1)
    await expect(page.getByTestId(/item-name-/).filter({ hasText: gammaName })).toHaveCount(1)
  })
})
