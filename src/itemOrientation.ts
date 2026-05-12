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

export const DEFAULT_ORIENTATION: ItemOrientation = 'neutral';

export const normalizeItemOrientation = (value: unknown): ItemOrientation => {
  if (typeof value !== 'string') return DEFAULT_ORIENTATION;
  return (ITEM_ORIENTATIONS as readonly string[]).includes(value)
    ? (value as ItemOrientation)
    : DEFAULT_ORIENTATION;
};

export const rotateOrientation = (
  orientation: ItemOrientation,
  quarterTurns: number,
): ItemOrientation => {
  const normalized = ((quarterTurns % 4) + 4) % 4;
  if (normalized === 0 || normalized === 2) return orientation;
  switch (orientation) {
    case 'horizontal':
      return 'vertical';
    case 'vertical':
      return 'horizontal';
    case 'diagonal-forward':
      return 'diagonal-backward';
    case 'diagonal-backward':
      return 'diagonal-forward';
    default:
      return orientation;
  }
};
