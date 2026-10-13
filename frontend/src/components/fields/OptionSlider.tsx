import type React from 'react';
import { Slider } from '../ui/slider';

type OptionSliderProps = {
  /** The options' short labels, in the slider's order. */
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
}) => (
  <div className="flex flex-col">
    <p data-test-id={`${testIdPrefix}-label`} className="text-sm font-medium text-foreground">
      {label}
    </p>
    <Slider
      min={0}
      max={options.length - 1}
      step={1}
      value={[index]}
      aria-label={ariaLabel}
      data-test-id={`${testIdPrefix}-slider`}
      onValueChange={([next]) => onChange(next ?? 0)}
    />
  </div>
);
