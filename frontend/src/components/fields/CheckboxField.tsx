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
  readOnly,
  required,
  autoFocus,
  onBlur,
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
      <Label htmlFor={generatedId}>
        <span className="flex items-center gap-3">
          <Checkbox
            id={generatedId}
            checked={value}
            disabled={disabled}
            required={required}
            autoFocus={autoFocus}
            aria-invalid={invalid || undefined}
            aria-describedby={getDescribedBy(descriptionId, errorId)}
            data-test-id={testId}
            onBlur={onBlur}
            onCheckedChange={(checked) => {
              if (!readOnly) {
                onChange(checked === true);
              }
            }}
          />
          {label && <span>{label}</span>}
        </span>
      </Label>
      {description && (
        <p id={descriptionId} className="text-xs text-slate-500 dark:text-slate-400">
          {description}
        </p>
      )}
      {invalid && errorMessage && (
        <p id={errorId} className="text-xs font-semibold text-red-600 dark:text-red-300">
          {errorMessage}
        </p>
      )}
    </div>
  );
};
