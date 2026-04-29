import React from 'react'

import type { FieldBaseProps, FieldIds, FieldLabelMode } from './types'
import {
  DEFAULT_DESCRIPTION_CLASSNAME,
  DEFAULT_ERROR_CLASSNAME,
  DEFAULT_LABEL_CLASSNAME,
} from './fieldShared'

export type FieldShellProps = FieldBaseProps & {
  children: (fieldIds: FieldIds) => React.ReactNode
  labelMode?: FieldLabelMode
}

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
