import { formatUsd } from './moneyUtils';

/**
 * An AI cost given in cents: from a dollar up in US dollars with their sign, such as "$1.84", and
 * below it in cents, to four decimals without the zeros at the end, such as "0.86 ¢" or
 * "0.0642 ¢", because a call costs a fraction of a cent.
 */
export const formatAiCost = (cents: number): string =>
  Math.abs(cents) >= 100 ? formatUsd(cents / 100) : `${Number(cents.toFixed(4))} ¢`;
