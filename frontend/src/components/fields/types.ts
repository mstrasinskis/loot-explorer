import type { ReactNode } from 'react';

export type FieldBaseProps = {
  label?: ReactNode;
  description?: ReactNode;
  invalid?: boolean;
  errorMessage?: ReactNode;
  disabled?: boolean;
  testId?: string;
};

export type FieldIds = {
  id: string;
  descriptionId?: string;
  errorId?: string;
};
