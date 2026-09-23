export const formatAiCost = (cents: number): string => {
  if (Math.abs(cents) >= 100) {
    return `${(cents / 100).toFixed(2)} USD`;
  }

  return `${cents.toFixed(4)} ¢`;
};
