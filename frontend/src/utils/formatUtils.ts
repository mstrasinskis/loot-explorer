const tokenFormat = new Intl.NumberFormat('en-US', {
  notation: 'compact',
  maximumSignificantDigits: 3,
});

/** A number of tokens, compact from a thousand up: "870", "4.54K", "1.21M". */
export const formatTokenCount = (tokens: number): string =>
  tokenFormat.format(Number.isFinite(tokens) ? tokens : 0);

/** A number of things, as the person reads it: "1 thing", "5 things". */
export const things = (count: number): string => `${count} ${count === 1 ? 'thing' : 'things'}`;
