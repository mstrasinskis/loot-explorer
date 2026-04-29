import type { ReactNode } from 'react'

import { FieldShell, getDescribedBy } from './FieldShell'
import type { FieldBaseProps, FieldValue, SelectFieldOption } from './types'

export type SelectFieldProps<TValue extends FieldValue> = FieldBaseProps & {
  value: TValue
  onChange: (value: TValue) => void
  options: readonly SelectFieldOption<TValue>[]
  placeholder?: ReactNode
  ariaLabel?: string
  controlClassName?: string
}

export const SelectField = <TValue extends FieldValue,>({
  value,
  onChange,
  options,
  placeholder,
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
}: SelectFieldProps<TValue>) => (
  <FieldShell {...baseProps} invalid={invalid}>
    {({ id, descriptionId, errorId }) => (
      <select
        id={id}
        value={String(value)}
        disabled={disabled}
        required={required}
        autoFocus={autoFocus}
        aria-label={ariaLabel}
        aria-invalid={invalid || undefined}
        aria-describedby={getDescribedBy(descriptionId, errorId)}
        data-test-id={testId}
        className={controlClassName}
        onBlur={onBlur}
        onChange={(event) => {
          if (readOnly) {
            return
          }

          const selectedValue = event.currentTarget.value
          const selectedOption = options.find((option) => String(option.value) === selectedValue)
          if (selectedOption) {
            onChange(selectedOption.value)
          }
        }}
      >
        {placeholder && <option value="" disabled>{placeholder}</option>}
        {options.map((option) => (
          <option key={String(option.value)} value={String(option.value)} disabled={option.disabled}>
            {option.label}
          </option>
        ))}
      </select>
    )}
  </FieldShell>
)
