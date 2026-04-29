import React from 'react'

import { FieldShell } from './FieldShell'
import { getDescribedBy } from './fieldShared'
import type { FieldBaseProps } from './types'
import { Input } from '../ui/input'

const formatMoneyValue = (value: number | null): string => (
  value === null || !Number.isFinite(value) ? '' : String(value)
)

const parseMoneyValue = (value: string): number | null | undefined => {
  const trimmedValue = value.trim()
  if (trimmedValue === '') {
    return null
  }

  const parsedValue = Number(trimmedValue.replace(',', '.'))
  return Number.isFinite(parsedValue) ? parsedValue : undefined
}

export type MoneyNumberFieldProps = FieldBaseProps & {
  value: number | null
  onChange: (value: number | null) => void
  placeholder?: string
  min?: number
  max?: number
  step?: number
  controlClassName?: string
}

export const MoneyNumberField: React.FC<MoneyNumberFieldProps> = ({
  value,
  onChange,
  placeholder,
  min,
  max,
  step,
  controlClassName,
  disabled,
  readOnly,
  required,
  autoFocus,
  onBlur,
  testId,
  invalid,
  ...baseProps
}) => {
  const [draftValue, setDraftValue] = React.useState(() => formatMoneyValue(value))
  const isFocusedRef = React.useRef(false)

  React.useEffect(() => {
    if (!isFocusedRef.current) {
      setDraftValue(formatMoneyValue(value))
    }
  }, [value])

  return (
    <FieldShell {...baseProps} invalid={invalid}>
      {({ id, descriptionId, errorId }) => (
        <Input
          id={id}
          type="text"
          inputMode="decimal"
          value={draftValue}
          placeholder={placeholder}
          disabled={disabled}
          readOnly={readOnly}
          required={required}
          autoFocus={autoFocus}
          aria-invalid={invalid || undefined}
          aria-describedby={getDescribedBy(descriptionId, errorId)}
          data-test-id={testId}
          className={controlClassName}
          onFocus={() => {
            isFocusedRef.current = true
          }}
          onBlur={() => {
            isFocusedRef.current = false
            const parsedValue = parseMoneyValue(draftValue)
            setDraftValue(parsedValue === undefined ? formatMoneyValue(value) : formatMoneyValue(parsedValue))
            onBlur?.()
          }}
          onChange={(event) => {
            const nextDraft = event.currentTarget.value
            setDraftValue(nextDraft)

            const parsedValue = parseMoneyValue(nextDraft)
            if (parsedValue === undefined) {
              return
            }

            const clampedValue = parsedValue === null
              ? null
              : Math.min(max ?? parsedValue, Math.max(min ?? parsedValue, parsedValue))
            onChange(clampedValue)
          }}
          step={step}
        />
      )}
    </FieldShell>
  )
}
