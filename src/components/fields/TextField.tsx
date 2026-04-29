import React from 'react'

import { FieldShell, getDescribedBy } from './FieldShell'
import type { FieldBaseProps } from './types'

export type TextFieldProps = FieldBaseProps & {
  value: string
  onChange: (value: string) => void
  type?: 'text' | 'search' | 'password' | 'date' | 'datetime-local' | 'number'
  placeholder?: string
  autoComplete?: string
  inputMode?: 'none' | 'text' | 'tel' | 'url' | 'email' | 'numeric' | 'decimal' | 'search'
  min?: string | number
  max?: string | number
  step?: string | number
  multiline?: boolean
  rows?: number
  ariaLabel?: string
  controlClassName?: string
}

export const TextField: React.FC<TextFieldProps> = ({
  value,
  onChange,
  type = 'text',
  placeholder,
  autoComplete,
  inputMode,
  min,
  max,
  step,
  multiline = false,
  rows,
  ariaLabel,
  controlClassName,
  disabled,
  readOnly,
  required,
  autoFocus,
  onBlur,
  testId,
  invalid,
  ...baseProps
}) => (
  <FieldShell {...baseProps} invalid={invalid}>
    {({ id, descriptionId, errorId }) => {
      const sharedProps = {
        id,
        value,
        placeholder,
        autoComplete,
        disabled,
        readOnly,
        required,
        autoFocus,
        'aria-label': ariaLabel,
        'aria-invalid': invalid || undefined,
        'aria-describedby': getDescribedBy(descriptionId, errorId),
        'data-test-id': testId,
        className: controlClassName,
        onBlur,
      }

      return multiline ? (
        <textarea
          {...sharedProps}
          rows={rows}
          onChange={(event) => onChange(event.currentTarget.value)}
        />
      ) : (
        <input
          {...sharedProps}
          type={type}
          inputMode={inputMode}
          min={min}
          max={max}
          step={step}
          onChange={(event) => onChange(event.currentTarget.value)}
        />
      )
    }}
  </FieldShell>
)
