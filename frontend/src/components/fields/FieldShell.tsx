import React from 'react';

import type { FieldBaseProps, FieldIds } from './types';
import { Label } from '../ui/label';

export type FieldShellProps = FieldBaseProps & {
  children: (fieldIds: FieldIds) => React.ReactNode;
};

export const FieldShell: React.FC<FieldShellProps> = ({
  label,
  description,
  invalid = false,
  errorMessage,
  children,
}) => {
  const fieldId = React.useId();
  const descriptionId = description ? `${fieldId}-description` : undefined;
  const errorId = invalid && errorMessage ? `${fieldId}-error` : undefined;

  return (
    <div className="space-y-2">
      {label && <Label htmlFor={fieldId}>{label}</Label>}
      {children({ id: fieldId, descriptionId, errorId })}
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
