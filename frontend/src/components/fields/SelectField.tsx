import type { ReactNode } from 'react';

import { FieldShell } from './FieldShell';
import { getDescribedBy } from './fieldShared';
import type { FieldBaseProps } from './types';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select';

export type SelectOption<TValue extends string> = {
  value: TValue;
  label: ReactNode;
};

export type SelectFieldProps<TValue extends string> = FieldBaseProps & {
  /** The name of the native select that Radix puts in a form beside the trigger. */
  name: string;
  value: TValue;
  onChange: (value: TValue) => void;
  options: readonly SelectOption<TValue>[];
};

/** A select over a closed list of strings, such as the category. */
export const SelectField = <TValue extends string>({
  name,
  value,
  onChange,
  options,
  disabled,
  testId,
  invalid,
  ...baseProps
}: SelectFieldProps<TValue>) => (
  <FieldShell {...baseProps} invalid={invalid}>
    {({ id, descriptionId, errorId }) => (
      <Select
        name={name}
        value={value}
        disabled={disabled}
        // The select only offers the options, so what comes back is one of their values.
        onValueChange={(next) => onChange(next as TValue)}
      >
        <SelectTrigger
          id={id}
          aria-invalid={invalid || undefined}
          aria-describedby={getDescribedBy(descriptionId, errorId)}
          data-test-id={testId}
          data-selected-value={value}
        >
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {options.map((option) => (
            <SelectItem key={option.value} value={option.value}>
              {option.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    )}
  </FieldShell>
);
