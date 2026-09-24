export const DEFAULT_MONEY_CONVERSION_RATE = 1;

/** Convert a stored USD value to display money units using the user's conversion rate. */
export const usdToMoney = (usdAmount: number, rate: number): number => usdAmount * rate;

/**
 * Format a money-unit amount as a display string (no currency symbol).
 * Uses compact notation for large values.
 */
export const formatMoneyAmount = (amount: number): string => {
  if (!Number.isFinite(amount)) return '0';
  if (amount >= 1_000_000) return `${(amount / 1_000_000).toFixed(1)}M`;
  if (amount >= 1_000) return `${(amount / 1_000).toFixed(1)}k`;
  return amount.toFixed(2);
};

/** Convert USD → money units and format as a display string. */
export const formatUsdAsMoney = (usdAmount: number, rate: number): string =>
  formatMoneyAmount(usdToMoney(usdAmount, rate));
