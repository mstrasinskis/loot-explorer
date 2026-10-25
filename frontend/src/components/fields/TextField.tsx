import type React from 'react';

import { FieldShell } from './FieldShell';
import { getDescribedBy } from './fieldShared';
import type { FieldBaseProps } from './types';
import { Input } from '../ui/input';
import { Textarea } from '../ui/textarea';

export type TextFieldProps = FieldBaseProps & {
  value: string;
  onChange: (value: string) => void;
  type?: 'text' | 'search' | 'password' | 'date' | 'datetime-local' | 'number';
  placeholder?: string;
  autoComplete?: string;
  inputMode?: 'none' | 'text' | 'tel' | 'url' | 'email' | 'numeric' | 'decimal' | 'search';
  min?: string | number;
  max?: string | number;
  step?: string | number;
  multiline?: boolean;
  rows?: number;
  ariaLabel?: string;
  required?: boolean;
  autoFocus?: boolean;
  maxLength?: number;
  /** Classes for the input, such as its width. */
  className?: string;
};

export const TextField: React.FC<TextFieldProps> = ({
  value,
  onChange,
  type = 'text',
  placeholder,
  autoComplete,
  inputMode,
  min,
  max,
  step,
  multiline = false,
  rows,
  ariaLabel,
  required,
  autoFocus,
  maxLength,
  className,
  disabled,
  testId,
  invalid,
  ...baseProps
}) => (
  <FieldShell {...baseProps} invalid={invalid}>
    {({ id, descriptionId, errorId }) => {
      const sharedProps = {
        id,
        value,
        placeholder,
        autoComplete,
        disabled,
        required,
        autoFocus,
        maxLength,
        className,
        'aria-label': ariaLabel,
        'aria-invalid': invalid || undefined,
        'aria-describedby': getDescribedBy(descriptionId, errorId),
        'data-test-id': testId,
      };

      return multiline ? (
        <Textarea
          {...sharedProps}
          rows={rows}
          onChange={(event) => onChange(event.currentTarget.value)}
        />
      ) : (
        <Input
          {...sharedProps}
          type={type}
          inputMode={inputMode}
          min={min}
          max={max}
          step={step}
          onChange={(event) => onChange(event.currentTarget.value)}
        />
      );
    }}
  </FieldShell>
);
