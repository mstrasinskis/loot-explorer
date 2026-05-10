import type React from 'react';
import { cn } from '@/lib/utils';
import { Slider } from '../ui/slider';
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

const optionToIndex = (value: number): number => {
  const idx = ANNUAL_USAGE_FREQUENCY_OPTIONS.findIndex((o) => o.value === value);
  return idx < 0 ? 0 : idx;
};

const indexToValue = (index: number): AnnualUsageFrequency =>
  ANNUAL_USAGE_FREQUENCY_OPTIONS[index]?.value ?? 0;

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

    // Switching to seasonal: pre-populate months with current stable value
    const months: SeasonalMonths =
      mode === 'seasonal' && usageFrequencyInput.mode === 'seasonal'
        ? usageFrequencyInput.months
        : ([...Array(12)].map(() => annualUsageFrequency) as SeasonalMonths);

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
    const monthValue = indexToValue(sliderIndex);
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
            const monthIndex = optionToIndex(monthValue);
            const monthLabel = ANNUAL_USAGE_FREQUENCY_OPTIONS[monthIndex]?.label ?? 'Never';
            return (
              <div key={month} className="flex items-center gap-2">
                <span className="w-7 shrink-0 text-xs text-muted-foreground">{month}</span>
                <div className="flex-1">
                  <Slider
                    min={0}
                    max={MAX_IDX}
                    step={1}
                    value={[monthIndex]}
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
