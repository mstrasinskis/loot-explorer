import type React from 'react';

import { FieldShell } from './FieldShell';
import { getDescribedBy } from './fieldShared';
import type { FieldBaseProps } from './types';
import { Label } from '../ui/label';
import { Switch } from '../ui/switch';

export type BooleanToggleFieldProps = FieldBaseProps & {
  value: boolean;
  onChange: (value: boolean) => void;
  ariaLabel?: string;
  labelContent?: React.ReactNode;
};

export const BooleanToggleField: React.FC<BooleanToggleFieldProps> = ({
  value,
  onChange,
  ariaLabel,
  labelContent,
  disabled,
  readOnly,
  testId,
  invalid,
  ...baseProps
}) => (
  <FieldShell {...baseProps} invalid={invalid}>
    {({ id, descriptionId, errorId }) => (
      <Label
        htmlFor={id}
        data-test-id={testId}
        role="switch"
        aria-checked={value}
        aria-label={ariaLabel}
        aria-invalid={invalid || undefined}
        aria-describedby={getDescribedBy(descriptionId, errorId)}
      >
        <span className="flex w-fit items-center gap-3">
          <Switch
            id={id}
            checked={value}
            disabled={disabled}
            onCheckedChange={(checked) => {
              if (!readOnly) {
                onChange(checked);
              }
            }}
          />
          {labelContent}
        </span>
      </Label>
    )}
  </FieldShell>
);
