import type React from 'react';
import { cn } from '@/lib/utils';
import { Slider } from '../../components/ui/slider';
import {
  ANNUAL_USAGE_FREQUENCY_OPTIONS,
  type AnnualUsageFrequency,
} from '../../annualUsageFrequency';
import {
  MONTHS_SHORT,
  calcAnnualFrequencyFromSeasonal,
  type SeasonalMonths,
  type UsageFrequencyInput,
  type UsageFrequencyMode,
} from '../../usageFrequencyInput';

const MODES: { value: UsageFrequencyMode; label: string }[] = [
  { value: 'never', label: 'Never' },
  { value: 'stable', label: 'Stable' },
  { value: 'seasonal', label: 'Seasonal' },
];

const MAX_IDX = ANNUAL_USAGE_FREQUENCY_OPTIONS.length - 1;
const MID_IDX = Math.floor(MAX_IDX / 2);
const MONTHLY_IDX = ANNUAL_USAGE_FREQUENCY_OPTIONS.findIndex((o) => o.label === 'Monthly') || 0;

// Seasonal sliders use a remapped set: Never (0) then Monthly onwards, skipping infrequent options.
const SEASONAL_OPTIONS: ReadonlyArray<(typeof ANNUAL_USAGE_FREQUENCY_OPTIONS)[number]> = [
  ANNUAL_USAGE_FREQUENCY_OPTIONS[0], // Never
  ...ANNUAL_USAGE_FREQUENCY_OPTIONS.slice(MONTHLY_IDX),
];
const SEASONAL_MAX_IDX = SEASONAL_OPTIONS.length - 1;

const optionToIndex = (value: number): number => {
  const idx = ANNUAL_USAGE_FREQUENCY_OPTIONS.findIndex((o) => o.value === value);
  return idx < 0 ? 0 : idx;
};

const indexToValue = (index: number): AnnualUsageFrequency =>
  ANNUAL_USAGE_FREQUENCY_OPTIONS[index]?.value ?? 0;

const seasonalOptionToIndex = (value: number): number => {
  const idx = SEASONAL_OPTIONS.findIndex((o) => o.value === value);
  if (idx >= 0) return idx;
  // Values between Never and Monthly snap to Monthly (index 1 in seasonal)
  return value === 0 ? 0 : 1;
};

const seasonalIndexToValue = (index: number): AnnualUsageFrequency =>
  SEASONAL_OPTIONS[index]?.value ?? 0;

// Clamp a stored value to the nearest valid seasonal option.
const clampToSeasonalValue = (value: number): AnnualUsageFrequency => {
  if (value === 0) return 0 as AnnualUsageFrequency;
  const globalIdx = optionToIndex(value);
  if (globalIdx < MONTHLY_IDX)
    return ANNUAL_USAGE_FREQUENCY_OPTIONS[MONTHLY_IDX]?.value ?? (0 as AnnualUsageFrequency);
  return value as AnnualUsageFrequency;
};

type Props = {
  annualUsageFrequency: AnnualUsageFrequency;
  usageFrequencyInput: UsageFrequencyInput;
  onChange: (updates: {
    annualUsageFrequency: AnnualUsageFrequency;
    usageFrequencyInput: UsageFrequencyInput;
  }) => void;
  testIdPrefix: string;
};

const AnnualUsageFrequencyField: React.FC<Props> = ({
  annualUsageFrequency,
  usageFrequencyInput,
  onChange,
  testIdPrefix,
}) => {
  const mode = usageFrequencyInput.mode;

  const handleModeChange = (nextMode: UsageFrequencyMode) => {
    if (nextMode === mode) return;

    if (nextMode === 'never') {
      onChange({ annualUsageFrequency: 0, usageFrequencyInput: { mode: 'never' } });
      return;
    }

    if (nextMode === 'stable') {
      onChange({ annualUsageFrequency, usageFrequencyInput: { mode: 'stable' } });
      return;
    }

    // Switching to seasonal: pre-populate months, clamping mid-range values to Monthly
    const months: SeasonalMonths =
      mode === 'seasonal' && usageFrequencyInput.mode === 'seasonal'
        ? (usageFrequencyInput.months.map(clampToSeasonalValue) as SeasonalMonths)
        : ([...Array(12)].map(() => clampToSeasonalValue(annualUsageFrequency)) as SeasonalMonths);

    onChange({
      annualUsageFrequency: calcAnnualFrequencyFromSeasonal(months),
      usageFrequencyInput: { mode: 'seasonal', months },
    });
  };

  const handleStableSlider = (index: number) => {
    const value = indexToValue(index);
    onChange({ annualUsageFrequency: value, usageFrequencyInput: { mode: 'stable' } });
  };

  const handleMonthSlider = (monthIndex: number, sliderIndex: number) => {
    if (usageFrequencyInput.mode !== 'seasonal') return;
    const monthValue = seasonalIndexToValue(sliderIndex);
    const newMonths = [...usageFrequencyInput.months] as SeasonalMonths;
    newMonths[monthIndex] = monthValue;
    onChange({
      annualUsageFrequency: calcAnnualFrequencyFromSeasonal(newMonths),
      usageFrequencyInput: { mode: 'seasonal', months: newMonths },
    });
  };

  const stableIndex = optionToIndex(annualUsageFrequency);
  const stableLabel = ANNUAL_USAGE_FREQUENCY_OPTIONS[stableIndex]?.label ?? 'Never';

  return (
    <div className="flex flex-col gap-2">
      <span className="text-sm font-medium text-slate-700 dark:text-slate-300">
        Usage Frequency
      </span>

      <div className="flex overflow-hidden rounded-lg border border-input">
        {MODES.map((m) => (
          <button
            key={m.value}
            type="button"
            data-test-id={`${testIdPrefix}-mode-${m.value}`}
            onClick={() => handleModeChange(m.value)}
            className={cn(
              'flex flex-1 items-center justify-center py-1.5 text-xs font-semibold uppercase tracking-wide transition-colors',
              mode === m.value
                ? 'bg-primary text-primary-foreground'
                : 'bg-background text-muted-foreground hover:bg-muted',
            )}
          >
            {m.label}
          </button>
        ))}
      </div>

      {mode === 'stable' && (
        <div>
          <p
            className="text-sm font-medium text-slate-700 dark:text-slate-100"
            data-test-id={`${testIdPrefix}-label`}
          >
            {stableLabel}
          </p>
          <div className="mt-1">
            <Slider
              min={0}
              max={MAX_IDX}
              step={1}
              value={[stableIndex]}
              data-test-id={`${testIdPrefix}-slider`}
              onValueChange={([index]) => handleStableSlider(index ?? 0)}
            />
            <div
              className="mt-2 flex justify-between gap-2 text-[10px] text-slate-500 dark:text-slate-400"
              aria-hidden="true"
            >
              <span>{ANNUAL_USAGE_FREQUENCY_OPTIONS[0]?.label}</span>
              <span>{ANNUAL_USAGE_FREQUENCY_OPTIONS[MID_IDX]?.label}</span>
              <span>{ANNUAL_USAGE_FREQUENCY_OPTIONS[MAX_IDX]?.label}</span>
            </div>
          </div>
        </div>
      )}

      {mode === 'seasonal' && usageFrequencyInput.mode === 'seasonal' && (
        <div className="flex flex-col gap-2">
          {MONTHS_SHORT.map((month, i) => {
            const monthValue = usageFrequencyInput.months[i] ?? 0;
            const monthSliderIndex = seasonalOptionToIndex(monthValue);
            const monthLabel = SEASONAL_OPTIONS[monthSliderIndex]?.label ?? 'Never';
            return (
              <div key={month} className="flex items-center gap-2">
                <span className="w-7 shrink-0 text-xs text-muted-foreground">{month}</span>
                <div className="flex-1">
                  <Slider
                    min={0}
                    max={SEASONAL_MAX_IDX}
                    step={1}
                    value={[monthSliderIndex]}
                    data-test-id={`${testIdPrefix}-month-${i}-slider`}
                    onValueChange={([index]) => handleMonthSlider(i, index ?? 0)}
                  />
                </div>
                <span className="w-28 shrink-0 text-right text-xs text-slate-600 dark:text-slate-400">
                  {monthLabel}
                </span>
              </div>
            );
          })}
          <p className="text-xs text-muted-foreground">Effective: {stableLabel}</p>
        </div>
      )}
    </div>
  );
};

export default AnnualUsageFrequencyField;
