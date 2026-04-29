import React from 'react'

import { FieldShell, getDescribedBy } from './FieldShell'
import type { FieldBaseProps } from './types'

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
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        disabled={disabled}
        autoFocus={autoFocus}
        aria-label={ariaLabel}
        aria-invalid={invalid || undefined}
        aria-describedby={getDescribedBy(descriptionId, errorId)}
        data-test-id={testId}
        className={controlClassName}
        onBlur={onBlur}
        onInput={(event) => {
          if (!readOnly) {
            onChange(Number(event.currentTarget.value))
          }
        }}
        onChange={(event) => {
          if (!readOnly) {
            onChange(Number(event.currentTarget.value))
          }
        }}
      />
    )}
  </FieldShell>
)
