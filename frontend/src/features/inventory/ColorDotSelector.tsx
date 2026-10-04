import type React from 'react';
import { RadioGroup as RadioGroupPrimitive } from 'radix-ui';
import { Button } from '../../components/ui/button';
import { RadioGroup } from '../../components/ui/radio-group';
import { ITEM_COLORS, toColorTestIdPart, type ItemColor } from '../../item/itemColor';
import ColorSwatch from './ColorSwatch';

interface ColorDotSelectorProps {
  label: React.ReactNode;
  value: ItemColor;
  onChange: (color: ItemColor) => void;
  // The group gets `${testIdPrefix}-color-input`, and each swatch `${testIdPrefix}-color-option-<color>`.
  testIdPrefix: string;
}

/** The color field: a radio group of swatch buttons, one per color. */
const ColorDotSelector: React.FC<ColorDotSelectorProps> = ({
  label,
  value,
  onChange,
  testIdPrefix,
}) => (
  <fieldset data-test-id={`${testIdPrefix}-color-input`} className="space-y-2">
    <legend className="text-sm font-medium text-slate-700 dark:text-slate-300">{label}</legend>
    <RadioGroup
      value={value}
      // The group only offers the colors, so what comes back is one of them.
      onValueChange={(next) => onChange(next as ItemColor)}
      className="flex flex-wrap"
    >
      {ITEM_COLORS.map((color) => (
        <RadioGroupPrimitive.Item key={color} value={color} asChild>
          <Button
            type="button"
            variant={color === value ? 'secondary' : 'outline'}
            size="icon"
            title={color}
            data-test-id={`${testIdPrefix}-color-option-${toColorTestIdPart(color)}`}
          >
            <ColorSwatch color={color} className="h-6 w-6" />
          </Button>
        </RadioGroupPrimitive.Item>
      ))}
    </RadioGroup>
  </fieldset>
);

export default ColorDotSelector;
