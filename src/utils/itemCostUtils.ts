import { DEFAULT_ANNUAL_USAGE_FREQUENCY, normalizeAnnualUsageFrequency } from '../annualUsageFrequency'

const MILLISECONDS_IN_DAY = 24 * 60 * 60 * 1000
const AVERAGE_DAYS_IN_MONTH = 30.4375
const AVERAGE_DAYS_IN_YEAR = 365.25
const MIN_MONTHS_OWNED = 1
const MIN_YEARS_OWNED_FOR_COST_PER_USE = 1
const MIN_USES_FOR_COST_PER_USE = 1

const sanitizeFiniteNumber = (value: number, fallback: number): number => {
  return Number.isFinite(value) ? value : fallback
}

export const normalizeAnnualUpkeep = (annualUpkeep: unknown): number => {
  if (typeof annualUpkeep !== 'number') {
    return 0
  }

  return Math.max(0, Math.round(sanitizeFiniteNumber(annualUpkeep, 0)))
}

export const calculateMonthsOwned = (purchaseDate: number, now: number = Date.now()): number => {
  const safeNow = sanitizeFiniteNumber(now, Date.now())
  const safePurchaseDate = sanitizeFiniteNumber(purchaseDate, safeNow)
  const millisecondsOwned = safeNow - safePurchaseDate

  if (millisecondsOwned <= 0) {
    return MIN_MONTHS_OWNED
  }

  const monthsOwned = millisecondsOwned / (AVERAGE_DAYS_IN_MONTH * MILLISECONDS_IN_DAY)
  return Math.max(MIN_MONTHS_OWNED, monthsOwned)
}

export const calculateRealMonthlyCost = (
  purchasePrice: number,
  purchaseDate: number,
  annualUpkeep: number = 0,
  now: number = Date.now()
): number => {
  const safePrice = Math.max(0, sanitizeFiniteNumber(purchasePrice, 0))
  const safeAnnualUpkeep = normalizeAnnualUpkeep(annualUpkeep)
  const monthsOwned = calculateMonthsOwned(purchaseDate, now)

  return safePrice / monthsOwned + safeAnnualUpkeep / 12
}

const calculateYearsOwned = (purchaseDate: number, now: number = Date.now()): number => {
  const safeNow = sanitizeFiniteNumber(now, Date.now())
  const safePurchaseDate = sanitizeFiniteNumber(purchaseDate, safeNow)
  const millisecondsOwned = safeNow - safePurchaseDate

  // CPU is annualized, so a brand-new item should still be evaluated against
  // at least one expected ownership year instead of a tiny partial-year slice.
  if (millisecondsOwned <= 0) {
    return MIN_YEARS_OWNED_FOR_COST_PER_USE
  }

  const yearsOwned = millisecondsOwned / (AVERAGE_DAYS_IN_YEAR * MILLISECONDS_IN_DAY)
  return Math.max(MIN_YEARS_OWNED_FOR_COST_PER_USE, yearsOwned)
}

const calculateAnnualUsageCount = (annualUsageFrequency: number): number => {
  const normalizedAnnualUsageFrequency = normalizeAnnualUsageFrequency(
    annualUsageFrequency,
    DEFAULT_ANNUAL_USAGE_FREQUENCY,
  )

  return AVERAGE_DAYS_IN_YEAR / normalizedAnnualUsageFrequency
}

export const calculateCostPerUse = (
  purchasePrice: number,
  purchaseDate: number,
  annualUpkeep: number = 0,
  annualUsageFrequency: number = DEFAULT_ANNUAL_USAGE_FREQUENCY,
  now: number = Date.now()
): number => {
  const safePrice = Math.max(0, sanitizeFiniteNumber(purchasePrice, 0))
  const safeAnnualUpkeep = normalizeAnnualUpkeep(annualUpkeep)
  const yearsOwned = calculateYearsOwned(purchaseDate, now)
  const annualUsageCount = calculateAnnualUsageCount(annualUsageFrequency)
  // CPU should never exceed the total assigned cost. Very rare AUF values can
  // estimate less than one use, so treat ownership as having at least one use.
  const totalUses = Math.max(MIN_USES_FOR_COST_PER_USE, annualUsageCount * yearsOwned)

  return (safePrice + safeAnnualUpkeep * yearsOwned) / totalUses
}
