import React from 'react'

import type { FieldBaseProps, FieldIds, FieldLabelMode } from './types'

export const DEFAULT_LABEL_CLASSNAME = 'block text-sm font-medium text-slate-700 dark:text-slate-300'
export const DEFAULT_DESCRIPTION_CLASSNAME = 'mt-1 text-xs text-slate-500 dark:text-slate-400'
export const DEFAULT_ERROR_CLASSNAME = 'mt-1 text-xs font-semibold text-red-600 dark:text-red-300'

export type FieldShellProps = FieldBaseProps & {
  children: (fieldIds: FieldIds) => React.ReactNode
  labelMode?: FieldLabelMode
}

export const getDescribedBy = (descriptionId?: string, errorId?: string): string | undefined => (
  [descriptionId, errorId].filter(Boolean).join(' ') || undefined
)

export const FieldShell: React.FC<FieldShellProps> = ({
  id,
  label,
  description,
  invalid = false,
  errorMessage,
  className,
  labelClassName = DEFAULT_LABEL_CLASSNAME,
  descriptionClassName = DEFAULT_DESCRIPTION_CLASSNAME,
  errorClassName = DEFAULT_ERROR_CLASSNAME,
  children,
  labelMode = 'label',
}) => {
  const generatedId = React.useId()
  const fieldId = id ?? generatedId
  const descriptionId = description ? `${fieldId}-description` : undefined
  const errorId = invalid && errorMessage ? `${fieldId}-error` : undefined
  const LabelTag = labelMode === 'legend' ? 'span' : 'label'
  const labelProps = labelMode === 'legend' ? {} : { htmlFor: fieldId }

  return (
    <div className={className}>
      {label && (
        <LabelTag {...labelProps} className={labelClassName}>
          {label}
        </LabelTag>
      )}
      {children({ id: fieldId, descriptionId, errorId })}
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
    </div>
  )
}
