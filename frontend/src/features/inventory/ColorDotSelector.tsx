import type React from 'react';
import { ToggleGroup as ToggleGroupPrimitive } from 'radix-ui';
import { Button } from '../../components/ui/button';
import {
  ITEM_COLORS,
  MAX_ITEM_COLORS,
  toColorTestIdPart,
  type ItemColor,
} from '../../item/itemColor';
import ColorSwatch from './ColorSwatch';

interface ColorDotSelectorProps {
  label: React.ReactNode;
  value: ItemColor[];
  onChange: (colors: ItemColor[]) => void;
  // The group gets `${testIdPrefix}-color-input`, and each swatch `${testIdPrefix}-color-option-<color>`.
  testIdPrefix: string;
}

/**
 * The colors field: a toggle per color, as a swatch button. The colors keep the order of the
 * picks, the dominant first, and the field holds 1 to MAX_ITEM_COLORS of them.
 */
const ColorDotSelector: React.FC<ColorDotSelectorProps> = ({
  label,
  value,
  onChange,
  testIdPrefix,
}) => {
  const isFull = value.length >= MAX_ITEM_COLORS;
  return (
    <fieldset data-test-id={`${testIdPrefix}-color-input`} className="space-y-2">
      <legend className="text-sm font-medium text-slate-700 dark:text-slate-300">{label}</legend>
      <ToggleGroupPrimitive.Root
        type="multiple"
        value={value}
        // The group only offers the colors, and appends a new pick. The last color stays.
        onValueChange={(next) => {
          if (next.length > 0) onChange(next as ItemColor[]);
        }}
        className="flex flex-wrap"
      >
        {ITEM_COLORS.map((color) => {
          const position = value.indexOf(color);
          const isPicked = position >= 0;
          return (
            <ToggleGroupPrimitive.Item
              key={color}
              value={color}
              disabled={isFull && !isPicked}
              asChild
            >
              <Button
                type="button"
                variant={isPicked ? 'secondary' : 'outline'}
                size="icon"
                title={color}
                className="relative"
                data-test-id={`${testIdPrefix}-color-option-${toColorTestIdPart(color)}`}
              >
                <ColorSwatch color={color} className="h-6 w-6" />
                {isPicked && value.length > 1 && (
                  <span
                    aria-hidden="true"
                    className="absolute -top-1 -right-1 flex size-4 items-center justify-center rounded-full bg-primary text-[10px] font-semibold text-primary-foreground"
                  >
                    {position + 1}
                  </span>
                )}
              </Button>
            </ToggleGroupPrimitive.Item>
          );
        })}
      </ToggleGroupPrimitive.Root>
      <p className="text-xs text-slate-500 dark:text-slate-400">
        Up to {MAX_ITEM_COLORS}, the main color first.
      </p>
    </fieldset>
  );
};

export default ColorDotSelector;
