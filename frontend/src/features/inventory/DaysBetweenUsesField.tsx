import type React from 'react';
import { OptionSlider } from '../../components/fields/OptionSlider';
import { DAYS_BETWEEN_USES_OPTIONS, type DaysBetweenUses } from '../../item/daysBetweenUses';

const LABELS = DAYS_BETWEEN_USES_OPTIONS.map((option) => option.label);

type Props = {
  value: DaysBetweenUses;
  onChange: (value: DaysBetweenUses) => void;
  testIdPrefix: string;
};

// One slider over the options, from Never on the left to Many times a day on the right.
const DaysBetweenUsesField: React.FC<Props> = ({ value, onChange, testIdPrefix }) => {
  const index = Math.max(
    0,
    DAYS_BETWEEN_USES_OPTIONS.findIndex((option) => option.value === value),
  );

  return (
    <div className="flex flex-col gap-2">
      <span className="text-sm font-medium text-slate-700 dark:text-slate-300">
        Usage Frequency
      </span>
      <OptionSlider
        options={LABELS}
        index={index}
        onChange={(next) => onChange(DAYS_BETWEEN_USES_OPTIONS[next]?.value ?? 0)}
        label={LABELS[index] ?? 'Never'}
        testIdPrefix={testIdPrefix}
      />
    </div>
  );
};

export default DaysBetweenUsesField;
