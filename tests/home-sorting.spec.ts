import { expect, test, type Page } from '@playwright/test'
import { createItemManually } from './utils/item-utils'
import { DEFAULT_ITEM_SIZE } from '../src/itemSize'
import { expectSelectValue, selectOptionByTestId } from './utils/select-utils'

const getVisibleItemNames = async (page: Page): Promise<string[]> => {
  const names = await page.locator('[data-test-id^="item-name-"]').allTextContents()
  return names.map((name) => name.trim())
}

const setSortDirection = async (page: Page, direction: 'asc' | 'desc') => {
  const toggle = page.getByTestId('home-sort-direction-toggle')
  const currentDirection = await toggle.getAttribute('data-sort-direction')
  if (currentDirection !== direction) {
    await toggle.click()
  }
  await expect(toggle).toHaveAttribute('data-sort-direction', direction)
}

type SortItemInput = {
  name: string
  size: string
  tags: string
  color: string
  material: string
  purchaseDate: string
  purchasePrice: string
  weight: string
}

const toTestIdPart = (value: string): string => (
  value.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/(^-|-$)/g, '')
)

const addItemManually = async (page: Page, item: SortItemInput) => {
  await page.goto('/')
  await page.getByTestId('home-add-menu-button').click()
  await page.getByTestId('add-manually-link').click()

  await expect(page).toHaveURL(/\/add-item$/)
  await page.getByTestId('item-name-input').fill(item.name)
  await expect(page.getByTestId('item-owner-me-toggle')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByTestId('item-owner-input')).toHaveCount(0)
  await page.getByTestId('item-description-input').fill('')
  await selectOptionByTestId(page, 'item-size-select', item.size)
  await page.getByTestId('item-tags-input').fill(item.tags)
  await selectOptionByTestId(page, 'item-material-select', item.material)
  await page.getByTestId('item-purchase-date-mode-date').click()
  await page.getByTestId('item-purchase-date-input').fill(item.purchaseDate)
  await page.getByTestId('item-price-input').fill(item.purchasePrice)
  await page.getByTestId('item-weight-input').fill(item.weight)
  await page.getByTestId('item-photo-tab').click()
  await page.getByTestId(`item-color-option-${toTestIdPart(item.color)}`).click()
  await page.getByTestId('save-item-button').click()

  await expect(page).toHaveURL('/')
  await expect(page.getByTestId(/item-name-/).filter({ hasText: item.name })).toHaveCount(1)
}

test.describe('home item sorting', () => {
  test('sorts by purchase date, price, monthly price, and weight in both directions', async ({ page }) => {
    const stamp = Date.now()
    const alphaName = `Sort Alpha ${stamp}`
    const betaName = `Sort Beta ${stamp}`
    const gammaName = `Sort Gamma ${stamp}`
    const deltaName = `Sort Delta ${stamp}`
    const epsilonName = `Sort Epsilon ${stamp}`

    await addItemManually(page, {
      name: alphaName,
      size: DEFAULT_ITEM_SIZE,
      tags: 'sort,alpha',
      color: 'black',
      material: 'metal',
      purchaseDate: '2026-01-01',
      purchasePrice: '100',
      weight: '2',
    })

    await addItemManually(page, {
      name: betaName,
      size: DEFAULT_ITEM_SIZE,
      tags: 'sort,beta',
      color: 'black',
      material: 'metal',
      purchaseDate: '2026-01-01',
      purchasePrice: '50',
      weight: '2',
    })

    await addItemManually(page, {
      name: gammaName,
      size: DEFAULT_ITEM_SIZE,
      tags: 'sort,gamma',
      color: 'black',
      material: 'metal',
      purchaseDate: '2026-03-01',
      purchasePrice: '100',
      weight: '1',
    })

    await addItemManually(page, {
      name: deltaName,
      size: DEFAULT_ITEM_SIZE,
      tags: 'sort,delta',
      color: 'black',
      material: 'metal',
      purchaseDate: '2025-12-01',
      purchasePrice: '100',
      weight: '3',
    })

    await addItemManually(page, {
      name: epsilonName,
      size: DEFAULT_ITEM_SIZE,
      tags: 'sort,epsilon',
      color: 'black',
      material: 'metal',
      purchaseDate: '2026-01-01',
      purchasePrice: '100',
      weight: '2',
    })

    await expect(page.getByTestId('home-sort-select')).toBeVisible()
    await expect(page.getByTestId('home-sort-direction-toggle')).toBeVisible()

    await selectOptionByTestId(page, 'home-sort-select', 'purchaseDate')

    await setSortDirection(page, 'desc')
    await expect.poll(() => getVisibleItemNames(page)).toEqual([
      gammaName,
      alphaName,
      epsilonName,
      betaName,
      deltaName,
    ])

    await setSortDirection(page, 'asc')
    await expect.poll(() => getVisibleItemNames(page)).toEqual([
      deltaName,
      alphaName,
      epsilonName,
      betaName,
      gammaName,
    ])

    await selectOptionByTestId(page, 'home-sort-select', 'price')

    await setSortDirection(page, 'asc')
    await expect.poll(() => getVisibleItemNames(page)).toEqual([
      betaName,
      gammaName,
      alphaName,
      epsilonName,
      deltaName,
    ])

    await setSortDirection(page, 'desc')
    await expect.poll(() => getVisibleItemNames(page)).toEqual([
      gammaName,
      alphaName,
      epsilonName,
      deltaName,
      betaName,
    ])

    await selectOptionByTestId(page, 'home-sort-select', 'realMonthlyPrice')

    await setSortDirection(page, 'asc')
    await expect.poll(() => getVisibleItemNames(page)).toEqual([
      betaName,
      deltaName,
      alphaName,
      epsilonName,
      gammaName,
    ])

    await setSortDirection(page, 'desc')
    await expect.poll(() => getVisibleItemNames(page)).toEqual([
      gammaName,
      alphaName,
      epsilonName,
      deltaName,
      betaName,
    ])

    await selectOptionByTestId(page, 'home-sort-select', 'weight')

    await setSortDirection(page, 'asc')
    await expect.poll(() => getVisibleItemNames(page)).toEqual([
      gammaName,
      betaName,
      alphaName,
      epsilonName,
      deltaName,
    ])

    await setSortDirection(page, 'desc')
    await expect.poll(() => getVisibleItemNames(page)).toEqual([
      deltaName,
      betaName,
      alphaName,
      epsilonName,
      gammaName,
    ])

    await page.reload()
    await expectSelectValue(page, 'home-sort-select', 'weight')
    await expect(page.getByTestId('home-sort-direction-toggle')).toHaveAttribute('data-sort-direction', 'desc')
    await expect.poll(() => getVisibleItemNames(page)).toEqual([
      deltaName,
      betaName,
      alphaName,
      epsilonName,
      gammaName,
    ])
  })

  test('sorts by cost per use in both directions', async ({ page }) => {
    const stamp = Date.now()
    const alphaName = `CPU Alpha ${stamp}`
    const betaName = `CPU Beta ${stamp}`
    const gammaName = `CPU Gamma ${stamp}`
    const deltaName = `CPU Delta ${stamp}`
    const epsilonName = `CPU Epsilon ${stamp}`

    await createItemManually(page, {
      name: alphaName,
      size: DEFAULT_ITEM_SIZE,
      tags: 'sort,cpu,alpha',
      color: 'black',
      material: 'metal',
      purchaseDate: '2026-01-01',
      purchasePrice: '100',
      annualUsageFrequency: 1,
      weight: '1',
    })

    await createItemManually(page, {
      name: betaName,
      size: DEFAULT_ITEM_SIZE,
      tags: 'sort,cpu,beta',
      color: 'black',
      material: 'metal',
      purchaseDate: '2026-01-01',
      purchasePrice: '40',
      annualUsageFrequency: 7,
      weight: '1',
    })

    await createItemManually(page, {
      name: gammaName,
      size: DEFAULT_ITEM_SIZE,
      tags: 'sort,cpu,gamma',
      color: 'black',
      material: 'metal',
      purchaseDate: '2026-01-01',
      purchasePrice: '20',
      annualUsageFrequency: 30.44,
      weight: '1',
    })

    await createItemManually(page, {
      name: deltaName,
      size: DEFAULT_ITEM_SIZE,
      tags: 'sort,cpu,delta',
      color: 'black',
      material: 'metal',
      purchaseDate: '2026-01-01',
      purchasePrice: '10',
      annualUsageFrequency: 182.63,
      weight: '1',
    })

    await createItemManually(page, {
      name: epsilonName,
      size: DEFAULT_ITEM_SIZE,
      tags: 'sort,cpu,epsilon',
      color: 'black',
      material: 'metal',
      purchaseDate: '2026-01-01',
      purchasePrice: '50',
      annualUsageFrequency: 487,
      weight: '1',
    })

    await selectOptionByTestId(page, 'home-sort-select', 'costPerUse')

    await setSortDirection(page, 'asc')
    await expect.poll(() => getVisibleItemNames(page)).toEqual([
      alphaName,
      betaName,
      gammaName,
      deltaName,
      epsilonName,
    ])

    await setSortDirection(page, 'desc')
    await expect.poll(() => getVisibleItemNames(page)).toEqual([
      epsilonName,
      deltaName,
      gammaName,
      betaName,
      alphaName,
    ])
  })
})
