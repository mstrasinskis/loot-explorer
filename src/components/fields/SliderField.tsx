import React from 'react'

import { FieldShell } from './FieldShell'
import { getDescribedBy } from './fieldShared'
import type { FieldBaseProps } from './types'
import { Slider } from '../ui/slider'

export type SliderFieldProps = FieldBaseProps & {
  value: number
  onChange: (value: number) => void
  min: number
  max: number
  step?: number
  ariaLabel?: string
  controlClassName?: string
}

export const SliderField: React.FC<SliderFieldProps> = ({
  value,
  onChange,
  min,
  max,
  step = 1,
  ariaLabel,
  controlClassName,
  disabled,
  readOnly,
  autoFocus,
  onBlur,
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
        autoFocus={autoFocus}
        aria-label={ariaLabel}
        aria-invalid={invalid || undefined}
        aria-describedby={getDescribedBy(descriptionId, errorId)}
        data-test-id={testId}
        className={controlClassName}
        onBlur={onBlur}
        onValueChange={(nextValue) => {
          if (!readOnly) {
            onChange(nextValue[0] ?? min)
          }
        }}
      />
    )}
  </FieldShell>
)
