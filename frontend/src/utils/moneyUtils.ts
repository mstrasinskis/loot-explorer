export const DEFAULT_MONEY_CONVERSION_RATE = 1;

/** Convert a stored USD value to display money units using the user's conversion rate. */
const usdToMoney = (usdAmount: number, rate: number): number => usdAmount * rate;

/**
 * Format a money-unit amount as a display string, with no currency symbol: a whole amount without
 * cents, and compact notation for large values.
 */
const formatMoneyAmount = (amount: number): string => {
  if (!Number.isFinite(amount)) return '0';
  if (amount >= 1_000_000) return `${(amount / 1_000_000).toFixed(1)}M`;
  if (amount >= 1_000) return `${(amount / 1_000).toFixed(1)}k`;
  const cents = Math.round(amount * 100);
  return cents % 100 === 0 ? String(cents / 100) : (cents / 100).toFixed(2);
};

/**
 * Convert USD → money units and format as a display string. At the default rate the amounts are
 * US dollars and have their sign; at another they are in the user's currency, whose sign the app
 * does not know.
 */
export const formatUsdAsMoney = (usdAmount: number, rate: number): string => {
  const amount = formatMoneyAmount(usdToMoney(usdAmount, rate));
  return rate === DEFAULT_MONEY_CONVERSION_RATE ? `$${amount}` : amount;
};
