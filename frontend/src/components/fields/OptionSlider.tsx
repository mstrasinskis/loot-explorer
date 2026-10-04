import type React from 'react';
import { Slider } from '../ui/slider';

type OptionSliderProps = {
  /** The options' short labels, in the slider's order. The first, the middle and the last show under it. */
  options: readonly string[];
  index: number;
  onChange: (index: number) => void;
  /** The selected option, worded for the user, above the slider. */
  label: string;
  ariaLabel?: string;
  /** The label gets `${testIdPrefix}-label` and the slider `${testIdPrefix}-slider`. */
  testIdPrefix: string;
};

/** A slider over a list of options, such as the usage frequencies. */
export const OptionSlider: React.FC<OptionSliderProps> = ({
  options,
  index,
  onChange,
  label,
  ariaLabel,
  testIdPrefix,
}) => {
  const last = options.length - 1;
  return (
    <div className="flex flex-col gap-2">
      <p
        data-test-id={`${testIdPrefix}-label`}
        className="text-sm font-medium text-slate-700 dark:text-slate-100"
      >
        {label}
      </p>
      <Slider
        min={0}
        max={last}
        step={1}
        value={[index]}
        aria-label={ariaLabel}
        data-test-id={`${testIdPrefix}-slider`}
        onValueChange={([next]) => onChange(next ?? 0)}
      />
      <div
        className="flex justify-between gap-2 text-[10px] text-slate-500 dark:text-slate-400"
        aria-hidden="true"
      >
        <span>{options[0]}</span>
        <span>{options[Math.floor(last / 2)]}</span>
        <span>{options[last]}</span>
      </div>
    </div>
  );
};
