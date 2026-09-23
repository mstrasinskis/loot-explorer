import { FieldShell } from './FieldShell';
import { getDescribedBy } from './fieldShared';
import type { FieldBaseProps, FieldValue, ToggleOption } from './types';
import { Button } from '../ui/button';

export type TwoValueToggleProps<TValue extends FieldValue | boolean> = FieldBaseProps & {
  value: TValue;
  onChange: (value: TValue) => void;
  options: readonly [ToggleOption<TValue>, ToggleOption<TValue>];
  ariaLabel?: string;
};

export const TwoValueToggle = <TValue extends FieldValue | boolean>({
  value,
  onChange,
  options,
  ariaLabel,
  disabled,
  readOnly,
  testId,
  invalid,
  ...baseProps
}: TwoValueToggleProps<TValue>) => (
  <FieldShell {...baseProps} invalid={invalid} labelMode="legend">
    {({ descriptionId, errorId }) => (
      <fieldset
        aria-label={ariaLabel}
        aria-invalid={invalid || undefined}
        aria-describedby={getDescribedBy(descriptionId, errorId)}
        data-test-id={testId}
        className="m-0 flex flex-wrap gap-2 border-0 p-0"
      >
        {options.map((option) => {
          const isActive = Object.is(option.value, value);
          return (
            <Button
              key={String(option.value)}
              type="button"
              variant={isActive ? 'secondary' : 'outline'}
              size="sm"
              data-test-id={option.testId}
              aria-pressed={isActive}
              disabled={disabled}
              onClick={() => {
                if (!readOnly) {
                  onChange(option.value);
                }
              }}
            >
              {option.label}
            </Button>
          );
        })}
      </fieldset>
    )}
  </FieldShell>
);
