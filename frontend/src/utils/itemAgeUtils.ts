import { UNKNOWN_PURCHASE_DATE_VALUE } from '../item/itemPurchaseDate';

const MS_PER_DAY = 24 * 60 * 60 * 1000;

export const formatItemAge = (purchaseDate: number, now: number = Date.now()): string => {
  if (purchaseDate === UNKNOWN_PURCHASE_DATE_VALUE) return 'Unknown';

  const days = Math.max(0, (now - purchaseDate) / MS_PER_DAY);

  if (days < 30.5) {
    const d = Math.floor(days);
    return d === 1 ? '1 day' : `${d} days`;
  }

  if (days < 62) {
    const weeks = Math.floor(days / 7);
    return weeks === 1 ? '1 week' : `${weeks} weeks`;
  }

  if (days < 365.25) {
    const months = Math.floor(days / 30.4375);
    return months === 1 ? '1 month' : `${months} months`;
  }

  const years = Math.floor(days / 365.25);
  const remainingMonths = Math.floor((days % 365.25) / 30.4375);
  return remainingMonths === 0 ? `${years} y` : `${years} y ${remainingMonths} m`;
};
