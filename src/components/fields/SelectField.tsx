import type { ReactNode } from 'react'

import { FieldShell } from './FieldShell'
import { getDescribedBy } from './fieldShared'
import type { FieldBaseProps, FieldValue, SelectFieldOption } from './types'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '../ui/select'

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
}: SelectFieldProps<TValue>) => {
  const selectedOptionIndex = options.findIndex((option) => String(option.value) === String(value))
  const getItemValue = (index: number) => `option-${index}`

  return (
    <FieldShell {...baseProps} invalid={invalid}>
      {({ id, descriptionId, errorId }) => (
        <Select
          value={selectedOptionIndex >= 0 ? getItemValue(selectedOptionIndex) : ''}
          disabled={disabled || readOnly}
          required={required}
          onValueChange={(selectedValue) => {
            const selectedOption = options.find((_, index) => getItemValue(index) === selectedValue)
            if (selectedOption) {
              onChange(selectedOption.value)
            }
          }}
        >
          <SelectTrigger
            id={id}
            autoFocus={autoFocus}
            aria-label={ariaLabel}
            aria-invalid={invalid || undefined}
            aria-describedby={getDescribedBy(descriptionId, errorId)}
            data-test-id={testId}
            data-selected-value={String(value)}
            className={controlClassName}
            onBlur={onBlur}
          >
            <SelectValue placeholder={placeholder} />
          </SelectTrigger>
          <SelectContent>
            {options.map((option, index) => (
              <SelectItem
                key={`${String(option.value)}-${index}`}
                value={getItemValue(index)}
                data-option-value={String(option.value)}
                disabled={option.disabled}
              >
                {option.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}
    </FieldShell>
  )
}
