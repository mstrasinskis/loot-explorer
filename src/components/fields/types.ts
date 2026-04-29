import type { ReactNode } from 'react'

export type FieldValue = string | number

export type FieldBaseProps = {
  id?: string
  label?: ReactNode
  description?: ReactNode
  invalid?: boolean
  errorMessage?: ReactNode
  disabled?: boolean
  readOnly?: boolean
  required?: boolean
  autoFocus?: boolean
  onBlur?: () => void
  testId?: string
  className?: string
  labelClassName?: string
  descriptionClassName?: string
  errorClassName?: string
}

export type FieldIds = {
  id: string
  descriptionId?: string
  errorId?: string
}

export type FieldLabelMode = 'label' | 'legend'

export type SelectFieldOption<TValue extends FieldValue> = {
  value: TValue
  label: ReactNode
  disabled?: boolean
}

export type ToggleOption<TValue extends FieldValue | boolean> = {
  value: TValue
  label: ReactNode
  testId?: string
}
