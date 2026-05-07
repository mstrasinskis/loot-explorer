// Values are days-between-uses. Ordered least-frequent → most-frequent for slider mapping
// (index 0 = leftmost = Never, last index = rightmost = Many times a day).
export const ANNUAL_USAGE_FREQUENCY_OPTIONS = [
  { label: 'Never',                value: 0 },
  { label: 'Hardly ever',          value: 487 },
  { label: 'Once or twice a year', value: 182.63 },
  { label: 'A few times a year',   value: 91.31 },
  { label: 'Every few months',     value: 60.88 },
  { label: 'Monthly',              value: 30.44 },
  { label: 'Every couple of weeks',value: 14 },
  { label: 'Weekly',               value: 7 },
  { label: 'A few times a week',   value: 3.5 },
  { label: 'Almost every day',     value: 2 },
  { label: 'Daily',                value: 1 },
  { label: 'Many times a day',     value: 0.25 },
] as const

export type AnnualUsageFrequency = (typeof ANNUAL_USAGE_FREQUENCY_OPTIONS)[number]['value']

export const DEFAULT_ANNUAL_USAGE_FREQUENCY: AnnualUsageFrequency = 0

const AUF_EPSILON = 0.01

const getMatchingAnnualUsageFrequencyOption = (
  value: unknown,
): (typeof ANNUAL_USAGE_FREQUENCY_OPTIONS)[number] | null => {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    return null
  }

  return ANNUAL_USAGE_FREQUENCY_OPTIONS.find((option) => Math.abs(option.value - value) < AUF_EPSILON) ?? null
}

export const normalizeAnnualUsageFrequency = (
  value: unknown,
  fallback: AnnualUsageFrequency = DEFAULT_ANNUAL_USAGE_FREQUENCY,
): AnnualUsageFrequency => {
  return getMatchingAnnualUsageFrequencyOption(value)?.value ?? fallback
}

export const getAnnualUsageFrequencyLabel = (value: unknown): string => {
  if (value === 0) return 'Never'
  const normalizedValue = normalizeAnnualUsageFrequency(value)
  return getMatchingAnnualUsageFrequencyOption(normalizedValue)?.label ?? 'Never'
}
