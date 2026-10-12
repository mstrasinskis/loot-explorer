const formatScaledValue = (value: number): string => {
  return Number.isInteger(value) ? value.toString() : value.toFixed(1).replace(/\.0$/, '');
};

export const formatTokenCount = (tokens: number): string => {
  const safeTokens = Number.isFinite(tokens) ? tokens : 0;
  const absTokens = Math.abs(safeTokens);
  const sign = safeTokens < 0 ? '-' : '';

  if (absTokens < 10_000) {
    return `${Math.round(safeTokens).toLocaleString('en-US')} tokens`;
  }

  if (absTokens < 1_000_000) {
    const value = absTokens / 1_000;
    return `${sign}${formatScaledValue(value)}K tokens`;
  }

  if (absTokens < 1_000_000_000_000) {
    const value = absTokens / 1_000_000;
    return `${sign}${formatScaledValue(value)}M tokens`;
  }

  const value = absTokens / 1_000_000_000_000;
  return `${sign}${formatScaledValue(value)}T tokens`;
};

/** A number of things, as the person reads it: "1 thing", "5 things". */
export const things = (count: number): string => `${count} ${count === 1 ? 'thing' : 'things'}`;
