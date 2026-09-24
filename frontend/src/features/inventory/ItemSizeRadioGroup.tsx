import type React from 'react';
import {
  ITEM_SIZES,
  ITEM_SIZE_OPTIONS,
  ITEM_SIZE_DESCRIPTIONS,
  type ItemSize,
} from './itemFormSchema';
import { RadioGroup, RadioGroupItem } from '../../components/ui/radio-group';
import { Field, FieldContent, FieldLabel, FieldDescription } from '../../components/ui/field';

type ItemSizeRadioGroupProps = {
  value: ItemSize;
  onChange: (size: ItemSize) => void;
  testIdPrefix?: string;
};

const ItemSizeRadioGroup: React.FC<ItemSizeRadioGroupProps> = ({
  value,
  onChange,
  testIdPrefix,
}) => {
  return (
    <RadioGroup value={value} onValueChange={(v) => onChange(v as ItemSize)} className="gap-2">
      {ITEM_SIZES.map((size) => {
        const id = testIdPrefix ? `${testIdPrefix}-size-${size}` : `size-${size}`;
        const label = ITEM_SIZE_OPTIONS.find((o) => o.value === size)?.label ?? size;
        return (
          <Field key={size} orientation="horizontal">
            <RadioGroupItem value={size} id={id} data-test-id={id} className="mt-0.5" />
            <FieldContent>
              <FieldLabel htmlFor={id}>{label}</FieldLabel>
              <FieldDescription>{ITEM_SIZE_DESCRIPTIONS[size]}</FieldDescription>
            </FieldContent>
          </Field>
        );
      })}
    </RadioGroup>
  );
};

export default ItemSizeRadioGroup;
