import { DEFAULT_DAYS_BETWEEN_USES, normalizeDaysBetweenUses } from '../item/daysBetweenUses';
import { UNKNOWN_PURCHASE_DATE_VALUE } from '../item/itemPurchaseDate';

const MILLISECONDS_IN_DAY = 24 * 60 * 60 * 1000;
const AVERAGE_DAYS_IN_YEAR = 365.25;
const MIN_YEARS_OWNED_FOR_COST_PER_USE = 1;
const MIN_USES_FOR_COST_PER_USE = 1;

const sanitizeFiniteNumber = (value: number, fallback: number): number => {
  return Number.isFinite(value) ? value : fallback;
};

export const normalizeAnnualUpkeep = (annualUpkeep: unknown): number => {
  if (typeof annualUpkeep !== 'number') {
    return 0;
  }

  return Math.max(0, Math.round(sanitizeFiniteNumber(annualUpkeep, 0)));
};

const calculateYearsOwned = (purchaseDate: number, now: number = Date.now()): number => {
  const safeNow = sanitizeFiniteNumber(now, Date.now());
  const safePurchaseDate = sanitizeFiniteNumber(purchaseDate, safeNow);
  const millisecondsOwned = safeNow - safePurchaseDate;

  // CPU is annualized, so a brand-new item should still be evaluated against
  // at least one expected ownership year instead of a tiny partial-year slice.
  if (millisecondsOwned <= 0) {
    return MIN_YEARS_OWNED_FOR_COST_PER_USE;
  }

  const yearsOwned = millisecondsOwned / (AVERAGE_DAYS_IN_YEAR * MILLISECONDS_IN_DAY);
  return Math.max(MIN_YEARS_OWNED_FOR_COST_PER_USE, yearsOwned);
};

/**
 * The cost of one use: 0 for an item that is never used, and null when the purchase date is
 * unknown, because the number of uses depends on how long the item has been owned.
 */
export const calculateCostPerUse = (
  purchasePrice: number,
  purchaseDate: number,
  annualUpkeep: number = 0,
  daysBetweenUses: number = DEFAULT_DAYS_BETWEEN_USES,
  now: number = Date.now(),
): number | null => {
  const normalizedDays = normalizeDaysBetweenUses(daysBetweenUses);
  if (normalizedDays === 0) return 0;
  if (purchaseDate === UNKNOWN_PURCHASE_DATE_VALUE) return null;
  const safePrice = Math.max(0, sanitizeFiniteNumber(purchasePrice, 0));
  const safeAnnualUpkeep = normalizeAnnualUpkeep(annualUpkeep);
  const yearsOwned = calculateYearsOwned(purchaseDate, now);
  const annualUseCount = AVERAGE_DAYS_IN_YEAR / normalizedDays;
  const totalUses = Math.max(MIN_USES_FOR_COST_PER_USE, annualUseCount * yearsOwned);

  return (safePrice + safeAnnualUpkeep * yearsOwned) / totalUses;
};
