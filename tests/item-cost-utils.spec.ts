import { expect, test } from '@playwright/test'
import { DEFAULT_ANNUAL_USAGE_FREQUENCY } from '../src/annualUsageFrequency'
import { calculateCostPerUse } from '../src/utils/itemCostUtils'

const MILLISECONDS_IN_DAY = 24 * 60 * 60 * 1000

test.describe('item cost utils', () => {
  test('calculates cost per use from purchase price, upkeep, years owned, and annual usage count', () => {
    const now = 365.25 * MILLISECONDS_IN_DAY

    const costPerUse = calculateCostPerUse(
      120,
      0,
      24,
      7,
      now,
    )

    const expectedCostPerUse = (120 + 24) / (365.25 / 7)
    expect(costPerUse).toBeCloseTo(expectedCostPerUse, 8)
  })

  test('uses the minimum one-year ownership window, one-use floor, and default annual usage fallback', () => {
    const now = 10 * MILLISECONDS_IN_DAY
    const purchaseDate = 11 * MILLISECONDS_IN_DAY

    const costPerUse = calculateCostPerUse(
      120,
      purchaseDate,
      24,
      999,
      now,
    )

    const expectedYearsOwned = 1
    const expectedAnnualUsageCount = 365.25 / DEFAULT_ANNUAL_USAGE_FREQUENCY
    const expectedCostPerUse = (
      120 + 24 * expectedYearsOwned
    ) / Math.max(1, expectedAnnualUsageCount * expectedYearsOwned)

    expect(costPerUse).toBeCloseTo(expectedCostPerUse, 8)
  })

  test('does not exceed the total assigned cost when expected uses are below one', () => {
    const now = 365.25 * MILLISECONDS_IN_DAY
    const purchaseDate = 0

    const costPerUse = calculateCostPerUse(
      100,
      purchaseDate,
      24,
      DEFAULT_ANNUAL_USAGE_FREQUENCY,
      now,
    )

    expect(costPerUse).toBeCloseTo(124, 8)
  })

  test('uses pause history to stop projecting AUF while paused', () => {
    const now = 365.25 * MILLISECONDS_IN_DAY

    const costPerUse = calculateCostPerUse(
      120,
      0,
      24,
      7,
      now,
      [[now / 2, 'pause']],
    )

    const expectedUses = (365.25 / 7) * 0.5
    expect(costPerUse).toBeCloseTo((120 + 24) / expectedUses, 8)
  })

  test('counts single-use history while paused', () => {
    const now = 365.25 * MILLISECONDS_IN_DAY

    const costPerUse = calculateCostPerUse(
      120,
      0,
      24,
      7,
      now,
      [[now / 2, 'pause'], [now * 0.75, 'single-use']],
    )

    const expectedUses = (365.25 / 7) * 0.5 + 1
    expect(costPerUse).toBeCloseTo((120 + 24) / expectedUses, 8)
  })
})
