import { ANNUAL_USAGE_FREQUENCY_OPTIONS, type AnnualUsageFrequency } from './annualUsageFrequency';

export type UsageFrequencyMode = 'never' | 'stable' | 'seasonal';

export type SeasonalMonths = [
  number,
  number,
  number,
  number,
  number,
  number,
  number,
  number,
  number,
  number,
  number,
  number,
];

export type UsageFrequencyInput =
  | { mode: 'never' }
  | { mode: 'stable' }
  | { mode: 'seasonal'; months: SeasonalMonths };

export const DEFAULT_USAGE_FREQUENCY_INPUT: UsageFrequencyInput = { mode: 'never' };

export const DEFAULT_SEASONAL_MONTHS: SeasonalMonths = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0];

export const MONTHS_SHORT = [
  'Jan',
  'Feb',
  'Mar',
  'Apr',
  'May',
  'Jun',
  'Jul',
  'Aug',
  'Sep',
  'Oct',
  'Nov',
  'Dec',
] as const;

const DAYS_IN_MONTH: SeasonalMonths = [31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];

export const calcAnnualFrequencyFromSeasonal = (months: SeasonalMonths): AnnualUsageFrequency => {
  let totalUses = 0;
  for (let i = 0; i < 12; i++) {
    const daysPerUse = months[i];
    if (daysPerUse != null && daysPerUse > 0) {
      totalUses += (DAYS_IN_MONTH[i] ?? 0) / daysPerUse;
    }
  }
  if (totalUses === 0) return 0 as AnnualUsageFrequency;
  const rawDaysPerUse = 365.25 / totalUses;
  // Find nearest predefined value
  let nearest =
    ANNUAL_USAGE_FREQUENCY_OPTIONS[0] as (typeof ANNUAL_USAGE_FREQUENCY_OPTIONS)[number];
  let nearestDist = Infinity;
  for (const option of ANNUAL_USAGE_FREQUENCY_OPTIONS) {
    const dist = Math.abs(option.value - rawDaysPerUse);
    if (dist < nearestDist) {
      nearestDist = dist;
      nearest = option;
    }
  }
  return nearest.value;
};

export const normalizeUsageFrequencyInput = (value: unknown): UsageFrequencyInput => {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    return DEFAULT_USAGE_FREQUENCY_INPUT;
  }
  const v = value as Record<string, unknown>;
  if (v.mode === 'never') return { mode: 'never' };
  if (v.mode === 'stable') return { mode: 'stable' };
  if (v.mode === 'seasonal' && Array.isArray(v.months) && v.months.length === 12) {
    const months = v.months.map((m: unknown) =>
      typeof m === 'number' && Number.isFinite(m) && m >= 0 ? m : 0,
    ) as SeasonalMonths;
    return { mode: 'seasonal', months };
  }
  return DEFAULT_USAGE_FREQUENCY_INPUT;
};

// For items that may predate the usageFrequencyInput field.
export const deriveUsageFrequencyInput = (item: {
  annualUsageFrequency: number;
  usageFrequencyInput?: unknown;
}): UsageFrequencyInput => {
  if (item.usageFrequencyInput != null) {
    return normalizeUsageFrequencyInput(item.usageFrequencyInput);
  }
  return item.annualUsageFrequency === 0 ? { mode: 'never' } : { mode: 'stable' };
};
