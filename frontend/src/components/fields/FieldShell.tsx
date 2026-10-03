import React from 'react';

import type { FieldBaseProps, FieldIds } from './types';
import { Label } from '../ui/label';

export type FieldShellProps = FieldBaseProps & {
  children: (fieldIds: FieldIds) => React.ReactNode;
};

export const FieldShell: React.FC<FieldShellProps> = ({
  id,
  label,
  description,
  invalid = false,
  errorMessage,
  children,
}) => {
  const generatedId = React.useId();
  const fieldId = id ?? generatedId;
  const descriptionId = description ? `${fieldId}-description` : undefined;
  const errorId = invalid && errorMessage ? `${fieldId}-error` : undefined;

  return (
    <div className="space-y-2">
      {label && <Label htmlFor={fieldId}>{label}</Label>}
      {children({ id: fieldId, descriptionId, errorId })}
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
