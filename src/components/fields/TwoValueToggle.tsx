import { FieldShell } from './FieldShell'
import { getDescribedBy } from './fieldShared'
import type { FieldBaseProps, FieldValue, ToggleOption } from './types'
import { Button } from '../ui/button'

export type TwoValueToggleProps<TValue extends FieldValue | boolean> = FieldBaseProps & {
  value: TValue
  onChange: (value: TValue) => void
  options: readonly [ToggleOption<TValue>, ToggleOption<TValue>]
  ariaLabel?: string
  groupClassName?: string
  buttonClassName?: string
  activeClassName?: string
  inactiveClassName?: string
}

export const TwoValueToggle = <TValue extends FieldValue | boolean,>({
  value,
  onChange,
  options,
  ariaLabel,
  groupClassName,
  buttonClassName = '',
  activeClassName = '',
  inactiveClassName = '',
  disabled,
  readOnly,
  testId,
  invalid,
  ...baseProps
}: TwoValueToggleProps<TValue>) => (
  <FieldShell {...baseProps} invalid={invalid} labelMode="legend">
    {({ descriptionId, errorId }) => (
      <div
        role="group"
        aria-label={ariaLabel}
        aria-invalid={invalid || undefined}
        aria-describedby={getDescribedBy(descriptionId, errorId)}
        data-test-id={testId}
        className={groupClassName}
      >
        {options.map((option) => {
          const isActive = Object.is(option.value, value)
          return (
            <Button
              key={String(option.value)}
              type="button"
              variant="ghost"
              size="sm"
              data-test-id={option.testId}
              aria-pressed={isActive}
              disabled={disabled}
              onClick={() => {
                if (!readOnly) {
                  onChange(option.value)
                }
              }}
              className={`${buttonClassName} ${isActive ? activeClassName : inactiveClassName}`}
            >
              {option.label}
            </Button>
          )
        })}
      </div>
    )}
  </FieldShell>
)
