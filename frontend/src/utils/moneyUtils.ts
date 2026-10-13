/**
 * Format an amount as a display string, with no currency symbol: a whole amount without cents,
 * and compact notation for large values.
 */
const formatMoneyAmount = (amount: number): string => {
  if (!Number.isFinite(amount)) return '0';
  if (amount >= 1_000_000) return `${(amount / 1_000_000).toFixed(1)}M`;
  if (amount >= 1_000) return `${(amount / 1_000).toFixed(1)}k`;
  const cents = Math.round(amount * 100);
  return cents % 100 === 0 ? String(cents / 100) : (cents / 100).toFixed(2);
};

/** Format an amount in US dollars, the app's only currency, as a display string with its sign. */
export const formatUsd = (usdAmount: number): string => `$${formatMoneyAmount(usdAmount)}`;
