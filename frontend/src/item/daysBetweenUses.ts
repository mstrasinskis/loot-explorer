// Values are days-between-uses. Ordered least-frequent → most-frequent for slider mapping
// (index 0 = leftmost = Never, last index = rightmost = Many times a day). The short labels fit
// the narrow rows of the capture review.
export const DAYS_BETWEEN_USES_OPTIONS = [
  { label: 'Never', shortLabel: 'Never', value: 0 },
  { label: 'Hardly ever', shortLabel: 'Hardly ever', value: 487 },
  { label: 'Once or twice a year', shortLabel: '1–2× a year', value: 182.63 },
  { label: 'A few times a year', shortLabel: 'Few × a year', value: 91.31 },
  { label: 'Every few months', shortLabel: 'Every few months', value: 60.88 },
  { label: 'Monthly', shortLabel: 'Monthly', value: 30.44 },
  { label: 'Every couple of weeks', shortLabel: 'Every 2 weeks', value: 14 },
  { label: 'Weekly', shortLabel: 'Weekly', value: 7 },
  { label: 'A few times a week', shortLabel: 'Few × a week', value: 3.5 },
  { label: 'Almost every day', shortLabel: 'Almost daily', value: 2 },
  { label: 'Daily', shortLabel: 'Daily', value: 1 },
  { label: 'Many times a day', shortLabel: 'Many × a day', value: 0.25 },
] as const;

export type DaysBetweenUses = (typeof DAYS_BETWEEN_USES_OPTIONS)[number]['value'];

export const DEFAULT_DAYS_BETWEEN_USES: DaysBetweenUses = 0;

const DAYS_EPSILON = 0.01;

const getMatchingDaysBetweenUsesOption = (
  value: unknown,
): (typeof DAYS_BETWEEN_USES_OPTIONS)[number] | null => {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    return null;
  }

  return (
    DAYS_BETWEEN_USES_OPTIONS.find((option) => Math.abs(option.value - value) < DAYS_EPSILON) ??
    null
  );
};

export const normalizeDaysBetweenUses = (
  value: unknown,
  fallback: DaysBetweenUses = DEFAULT_DAYS_BETWEEN_USES,
): DaysBetweenUses => {
  return getMatchingDaysBetweenUsesOption(value)?.value ?? fallback;
};

export const getDaysBetweenUsesLabel = (value: unknown): string => {
  if (value === 0) return 'Never';
  const normalizedValue = normalizeDaysBetweenUses(value);
  return getMatchingDaysBetweenUsesOption(normalizedValue)?.label ?? 'Never';
};
