import React from 'react'

import { FieldShell, getDescribedBy } from './FieldShell'
import type { FieldBaseProps } from './types'

export type BooleanToggleFieldProps = FieldBaseProps & {
  value: boolean
  onChange: (value: boolean) => void
  ariaLabel?: string
  controlClassName?: string
  labelContent?: React.ReactNode
}

export const BooleanToggleField: React.FC<BooleanToggleFieldProps> = ({
  value,
  onChange,
  ariaLabel,
  controlClassName,
  labelContent,
  disabled,
  readOnly,
  testId,
  invalid,
  ...baseProps
}) => (
  <FieldShell {...baseProps} invalid={invalid}>
    {({ descriptionId, errorId }) => (
      <button
        type="button"
        role="switch"
        aria-checked={value}
        aria-label={ariaLabel}
        aria-invalid={invalid || undefined}
        aria-describedby={getDescribedBy(descriptionId, errorId)}
        data-test-id={testId}
        disabled={disabled}
        onClick={() => {
          if (!readOnly) {
            onChange(!value)
          }
        }}
        className={controlClassName}
      >
        {labelContent}
      </button>
    )}
  </FieldShell>
)
