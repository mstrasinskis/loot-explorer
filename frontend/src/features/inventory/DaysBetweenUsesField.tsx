import type React from 'react';
import { Slider } from '../../components/ui/slider';
import { DAYS_BETWEEN_USES_OPTIONS, type DaysBetweenUses } from '../../item/daysBetweenUses';

const MAX_IDX = DAYS_BETWEEN_USES_OPTIONS.length - 1;
const MID_IDX = Math.floor(MAX_IDX / 2);

const optionToIndex = (value: number): number => {
  const idx = DAYS_BETWEEN_USES_OPTIONS.findIndex((o) => o.value === value);
  return idx < 0 ? 0 : idx;
};

const indexToValue = (index: number): DaysBetweenUses =>
  DAYS_BETWEEN_USES_OPTIONS[index]?.value ?? 0;

type Props = {
  value: DaysBetweenUses;
  onChange: (value: DaysBetweenUses) => void;
  testIdPrefix: string;
};

// One slider over the options, from Never on the left to Many times a day on the right.
const DaysBetweenUsesField: React.FC<Props> = ({ value, onChange, testIdPrefix }) => {
  const index = optionToIndex(value);
  const label = DAYS_BETWEEN_USES_OPTIONS[index]?.label ?? 'Never';

  return (
    <div className="flex flex-col gap-2">
      <span className="text-sm font-medium text-slate-700 dark:text-slate-300">
        Usage Frequency
      </span>
      <div>
        <p
          className="text-sm font-medium text-slate-700 dark:text-slate-100"
          data-test-id={`${testIdPrefix}-label`}
        >
          {label}
        </p>
        <div className="mt-1">
          <Slider
            min={0}
            max={MAX_IDX}
            step={1}
            value={[index]}
            data-test-id={`${testIdPrefix}-slider`}
            onValueChange={([next]) => onChange(indexToValue(next ?? 0))}
          />
          <div
            className="mt-2 flex justify-between gap-2 text-[10px] text-slate-500 dark:text-slate-400"
            aria-hidden="true"
          >
            <span>{DAYS_BETWEEN_USES_OPTIONS[0]?.label}</span>
            <span>{DAYS_BETWEEN_USES_OPTIONS[MID_IDX]?.label}</span>
            <span>{DAYS_BETWEEN_USES_OPTIONS[MAX_IDX]?.label}</span>
          </div>
        </div>
      </div>
    </div>
  );
};

export default DaysBetweenUsesField;
