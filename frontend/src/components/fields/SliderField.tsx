import type React from 'react';

import { FieldShell } from './FieldShell';
import { getDescribedBy } from './fieldShared';
import type { FieldBaseProps } from './types';
import { Slider } from '../ui/slider';

export type SliderFieldProps = FieldBaseProps & {
  value: number;
  onChange: (value: number) => void;
  min: number;
  max: number;
  step?: number;
  ariaLabel?: string;
};

export const SliderField: React.FC<SliderFieldProps> = ({
  value,
  onChange,
  min,
  max,
  step = 1,
  ariaLabel,
  disabled,
  testId,
  invalid,
  ...baseProps
}) => (
  <FieldShell {...baseProps} invalid={invalid}>
    {({ id, descriptionId, errorId }) => (
      <Slider
        id={id}
        min={min}
        max={max}
        step={step}
        value={[value]}
        disabled={disabled}
        aria-label={ariaLabel}
        aria-invalid={invalid || undefined}
        aria-describedby={getDescribedBy(descriptionId, errorId)}
        data-test-id={testId}
        onValueChange={(nextValue) => onChange(nextValue[0] ?? min)}
      />
    )}
  </FieldShell>
);
