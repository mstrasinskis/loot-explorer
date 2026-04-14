const MILLISECONDS_IN_DAY = 24 * 60 * 60 * 1000
const AVERAGE_DAYS_IN_MONTH = 30.4375
const MIN_MONTHS_OWNED = 1

const sanitizeFiniteNumber = (value: number, fallback: number): number => {
  return Number.isFinite(value) ? value : fallback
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
  now: number = Date.now()
): number => {
  const safePrice = Math.max(0, sanitizeFiniteNumber(purchasePrice, 0))
  const monthsOwned = calculateMonthsOwned(purchaseDate, now)

  return safePrice / monthsOwned
}
