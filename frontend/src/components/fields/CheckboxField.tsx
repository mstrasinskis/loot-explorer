import React from 'react';

import { getDescribedBy } from './fieldShared';
import type { FieldBaseProps } from './types';
import { Checkbox } from '../ui/checkbox';
import { Label } from '../ui/label';

export type CheckboxFieldProps = FieldBaseProps & {
  value: boolean;
  onChange: (value: boolean) => void;
};

export const CheckboxField: React.FC<CheckboxFieldProps> = ({
  value,
  onChange,
  label,
  disabled,
  testId,
  invalid,
  description,
  errorMessage,
}) => {
  const generatedId = React.useId();
  const descriptionId = description ? `${generatedId}-description` : undefined;
  const errorId = invalid && errorMessage ? `${generatedId}-error` : undefined;

  return (
    <div className="space-y-2">
      <Label htmlFor={generatedId} className="min-h-11">
        <span className="flex items-center gap-3">
          <Checkbox
            id={generatedId}
            checked={value}
            disabled={disabled}
            aria-invalid={invalid || undefined}
            aria-describedby={getDescribedBy(descriptionId, errorId)}
            data-test-id={testId}
            onCheckedChange={(checked) => onChange(checked === true)}
          />
          {label && <span>{label}</span>}
        </span>
      </Label>
      {description && (
        <p id={descriptionId} className="text-sm text-muted-foreground">
          {description}
        </p>
      )}
      {invalid && errorMessage && (
        <p id={errorId} className="text-sm text-destructive">
          {errorMessage}
        </p>
      )}
    </div>
  );
};
