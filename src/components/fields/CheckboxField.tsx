import React from 'react'

import { DEFAULT_DESCRIPTION_CLASSNAME, DEFAULT_ERROR_CLASSNAME, getDescribedBy } from './FieldShell'
import type { FieldBaseProps } from './types'

export type CheckboxFieldProps = FieldBaseProps & {
  value: boolean
  onChange: (value: boolean) => void
  controlClassName?: string
  labelContentClassName?: string
}

export const CheckboxField: React.FC<CheckboxFieldProps> = ({
  value,
  onChange,
  label,
  controlClassName,
  labelContentClassName,
  disabled,
  readOnly,
  required,
  autoFocus,
  onBlur,
  testId,
  invalid,
  className,
  description,
  errorMessage,
  descriptionClassName,
  errorClassName,
}) => {
  const generatedId = React.useId()
  const descriptionId = description ? `${generatedId}-description` : undefined
  const errorId = invalid && errorMessage ? `${generatedId}-error` : undefined

  return (
    <div>
      <label className={className}>
        <input
          id={generatedId}
          type="checkbox"
          checked={value}
          disabled={disabled}
          required={required}
          autoFocus={autoFocus}
          aria-invalid={invalid || undefined}
          aria-describedby={getDescribedBy(descriptionId, errorId)}
          data-test-id={testId}
          className={controlClassName}
          onBlur={onBlur}
          onChange={(event) => {
            if (!readOnly) {
              onChange(event.currentTarget.checked)
            }
          }}
        />
        {label && <span className={labelContentClassName}>{label}</span>}
      </label>
      {description && (
        <p id={descriptionId} className={descriptionClassName ?? DEFAULT_DESCRIPTION_CLASSNAME}>
          {description}
        </p>
      )}
      {invalid && errorMessage && (
        <p id={errorId} className={errorClassName ?? DEFAULT_ERROR_CLASSNAME}>
          {errorMessage}
        </p>
      )}
    </div>
  )
}
