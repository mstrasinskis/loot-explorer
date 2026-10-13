import { DEFAULT_MONEY_CONVERSION_RATE, formatUsdAsMoney } from './moneyUtils';

/**
 * An AI cost given in cents: from a dollar up in US dollars with their sign, such as "$1.84", and
 * below it in cents, to four decimals without the zeros at the end, such as "0.86 ¢" or
 * "0.0642 ¢", because a call costs a fraction of a cent.
 */
export const formatAiCost = (cents: number): string =>
  Math.abs(cents) >= 100
    ? formatUsdAsMoney(cents / 100, DEFAULT_MONEY_CONVERSION_RATE)
    : `${Number(cents.toFixed(4))} ¢`;
