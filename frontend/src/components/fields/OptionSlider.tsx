import type React from 'react';
import { Slider as SliderPrimitive } from 'radix-ui';
import { cn } from '../../lib/utils';

type OptionSliderProps = {
  /** The options' short labels, in the slider's order. */
  options: readonly string[];
  index: number;
  onChange: (index: number) => void;
  /** The selected option, worded for the user, above the slider, and the slider's value text. */
  label: string;
  /** The field's name, before the selected option, where nothing else names the slider. */
  name?: string;
  /** Classes for the name, such as hiding it in a table whose header names the column. */
  nameClassName?: string;
  /** The slider's accessible name. */
  ariaLabel?: string;
  disabled?: boolean;
  className?: string;
  /** The label gets `${testIdPrefix}-label` and the slider `${testIdPrefix}-slider`. */
  testIdPrefix: string;
};

/**
 * A slider over a list of options, such as the usage frequencies. It is built on Radix's slider
 * rather than shadcn's, whose thumb takes neither a name nor a value text.
 */
export const OptionSlider: React.FC<OptionSliderProps> = ({
  options,
  index,
  onChange,
  label,
  name,
  nameClassName,
  ariaLabel,
  disabled = false,
  className,
  testIdPrefix,
}) => (
  <div className={cn('flex flex-col', disabled && 'opacity-50', className)}>
    <p className="flex justify-between gap-2 text-sm">
      {name && (
        <span aria-hidden="true" className={cn('text-muted-foreground', nameClassName)}>
          {name}
        </span>
      )}
      <span data-test-id={`${testIdPrefix}-label`} className="font-medium text-foreground">
        {label}
      </span>
    </p>
    <SliderPrimitive.Root
      min={0}
      max={options.length - 1}
      step={1}
      value={[index]}
      disabled={disabled}
      // The input that Radix puts in a form, which a browser asks to have a name. `name` above is
      // the visible one.
      name={testIdPrefix}
      data-test-id={`${testIdPrefix}-slider`}
      onValueChange={([next]) => onChange(next ?? 0)}
      className="relative flex h-11 w-full touch-none items-center select-none"
    >
      <SliderPrimitive.Track className="relative h-1 grow overflow-hidden rounded-full bg-border">
        <SliderPrimitive.Range className="absolute h-full bg-primary" />
      </SliderPrimitive.Track>
      <SliderPrimitive.Thumb
        aria-label={ariaLabel}
        aria-valuetext={label}
        className="block size-3.5 rounded-full bg-primary"
      />
    </SliderPrimitive.Root>
  </div>
);
