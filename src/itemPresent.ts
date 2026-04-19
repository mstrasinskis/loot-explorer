export const PRESENT_LABEL = 'Present'
export const PRESENT_SEARCH_TEXT = 'present'

const sanitizeFiniteNumber = (value: number, fallback: number): number => (
  Number.isFinite(value) ? value : fallback
)

export const normalizeItemIsPresent = (value: unknown): boolean => value === true

export const normalizeItemPurchasePrice = (
  purchasePrice: number,
  isPresent: boolean,
): number => {
  if (isPresent) {
    return 0
  }

  return Math.max(0, sanitizeFiniteNumber(purchasePrice, 0))
}

export const formatItemPurchasePrice = (
  purchasePrice: number,
  isPresent: boolean,
): string => {
  if (isPresent) {
    return PRESENT_LABEL
  }

  return `$${normalizeItemPurchasePrice(purchasePrice, false).toFixed(2)}`
}
