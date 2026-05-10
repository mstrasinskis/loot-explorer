import React from 'react';
import * as RadioGroupPrimitive from '@radix-ui/react-radio-group';

import { getDescribedBy } from './fieldShared';
import type { FieldBaseProps, FieldValue } from './types';
import { RadioGroup } from '../ui/radio-group';
import { Button } from '../ui/button';

export type ColorSelectFieldProps<TColor extends FieldValue> = FieldBaseProps & {
  value: TColor;
  onChange: (value: TColor) => void;
  options: readonly TColor[];
  getOptionLabel?: (value: TColor) => string;
  getOptionTestIdPart?: (value: TColor) => string;
  renderOption: (value: TColor) => React.ReactNode;
  testIdPrefix: string;
};

export const ColorSelectField = <TColor extends FieldValue>({
  id,
  label,
  description,
  invalid = false,
  errorMessage,
  value,
  onChange,
  options,
  getOptionLabel = (option) => String(option),
  getOptionTestIdPart = (option) => String(option),
  renderOption,
  testIdPrefix,
  disabled,
  readOnly,
  required,
}: ColorSelectFieldProps<TColor>) => {
  const generatedName = React.useId();
  const fieldId = id ?? generatedName;
  const descriptionId = description ? `${fieldId}-description` : undefined;
  const errorId = invalid && errorMessage ? `${fieldId}-error` : undefined;
  const selectedOptionIndex = options.findIndex((option) => Object.is(option, value));
  const getItemValue = (index: number) => `option-${index}`;

  return (
    <fieldset
      data-test-id={`${testIdPrefix}-color-input`}
      aria-invalid={invalid || undefined}
      aria-describedby={getDescribedBy(descriptionId, errorId)}
      disabled={disabled}
      className="space-y-2"
    >
      {label && (
        <legend className="text-sm font-medium text-slate-700 dark:text-slate-300">{label}</legend>
      )}
      <RadioGroup
        value={selectedOptionIndex >= 0 ? getItemValue(selectedOptionIndex) : ''}
        disabled={disabled}
        required={required}
        aria-describedby={getDescribedBy(descriptionId, errorId)}
        className="flex flex-wrap"
        onValueChange={(selectedValue) => {
          if (readOnly) {
            return;
          }

          const selectedOption = options.find((_, index) => getItemValue(index) === selectedValue);
          if (selectedOption) {
            onChange(selectedOption);
          }
        }}
      >
        {options.map((option, index) => {
          const selected = Object.is(option, value);
          const itemValue = getItemValue(index);
          return (
            <RadioGroupPrimitive.Item key={String(option)} value={itemValue} asChild>
              <Button
                type="button"
                variant={selected ? 'secondary' : 'outline'}
                size="icon"
                title={getOptionLabel(option)}
                data-test-id={`${testIdPrefix}-color-option-${getOptionTestIdPart(option)}`}
                onClick={() => {
                  if (!readOnly) {
                    onChange(option);
                  }
                }}
              >
                {renderOption(option)}
              </Button>
            </RadioGroupPrimitive.Item>
          );
        })}
      </RadioGroup>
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
    </fieldset>
  );
};
