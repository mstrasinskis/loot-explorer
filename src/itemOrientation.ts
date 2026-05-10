export const ITEM_ORIENTATIONS = [
  'horizontal',
  'vertical',
  'diagonal-forward',
  'diagonal-backward',
  'neutral',
] as const;

export type ItemOrientation = (typeof ITEM_ORIENTATIONS)[number];

export const ITEM_ORIENTATION_OPTIONS: ReadonlyArray<{ value: ItemOrientation; label: string }> = [
  { value: 'horizontal', label: 'Horizontal' },
  { value: 'vertical', label: 'Vertical' },
  { value: 'diagonal-forward', label: 'Diagonal ↗' },
  { value: 'diagonal-backward', label: 'Diagonal ↘' },
  { value: 'neutral', label: 'Neutral' },
];

export const normalizeItemOrientation = (value: unknown): ItemOrientation | undefined => {
  if (typeof value !== 'string') return undefined;
  return (ITEM_ORIENTATIONS as readonly string[]).includes(value)
    ? (value as ItemOrientation)
    : undefined;
};
