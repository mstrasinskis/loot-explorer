import React from 'react'

import {
  DEFAULT_DESCRIPTION_CLASSNAME,
  DEFAULT_ERROR_CLASSNAME,
  DEFAULT_LABEL_CLASSNAME,
  getDescribedBy,
} from './FieldShell'
import type { FieldBaseProps, FieldValue } from './types'

export type ColorSelectFieldProps<TColor extends FieldValue> = FieldBaseProps & {
  value: TColor
  onChange: (value: TColor) => void
  options: readonly TColor[]
  getOptionLabel?: (value: TColor) => string
  getOptionTestIdPart?: (value: TColor) => string
  renderOption: (value: TColor) => React.ReactNode
  optionClassName?: string
  selectedOptionClassName?: string
  unselectedOptionClassName?: string
  testIdPrefix: string
}

export const ColorSelectField = <TColor extends FieldValue,>({
  id,
  label,
  description,
  invalid = false,
  errorMessage,
  className,
  labelClassName = DEFAULT_LABEL_CLASSNAME,
  descriptionClassName = DEFAULT_DESCRIPTION_CLASSNAME,
  errorClassName = DEFAULT_ERROR_CLASSNAME,
  value,
  onChange,
  options,
  getOptionLabel = (option) => String(option),
  getOptionTestIdPart = (option) => String(option),
  renderOption,
  optionClassName = '',
  selectedOptionClassName = '',
  unselectedOptionClassName = '',
  testIdPrefix,
  disabled,
  readOnly,
  required,
}: ColorSelectFieldProps<TColor>) => {
  const generatedName = React.useId()
  const fieldId = id ?? generatedName
  const descriptionId = description ? `${fieldId}-description` : undefined
  const errorId = invalid && errorMessage ? `${fieldId}-error` : undefined

  return (
    <fieldset
      data-test-id={`${testIdPrefix}-color-input`}
      aria-invalid={invalid || undefined}
      aria-describedby={getDescribedBy(descriptionId, errorId)}
      disabled={disabled}
      className={className}
    >
      {label && <legend className={labelClassName}>{label}</legend>}
      <div className="flex flex-wrap">
        {options.map((option) => {
          const selected = Object.is(option, value)
          return (
            <label
              key={String(option)}
              title={getOptionLabel(option)}
              data-test-id={`${testIdPrefix}-color-option-${getOptionTestIdPart(option)}`}
              className={optionClassName}
            >
              <input
                type="radio"
                name={generatedName}
                value={String(option)}
                checked={selected}
                required={required}
                onChange={() => {
                  if (!readOnly) {
                    onChange(option)
                  }
                }}
                className="peer sr-only"
              />
              <span className={selected ? selectedOptionClassName : unselectedOptionClassName}>
                {renderOption(option)}
              </span>
            </label>
          )
        })}
      </div>
      {description && (
        <p id={descriptionId} className={descriptionClassName}>
          {description}
        </p>
      )}
      {invalid && errorMessage && (
        <p id={errorId} className={errorClassName}>
          {errorMessage}
        </p>
      )}
    </fieldset>
  )
}
