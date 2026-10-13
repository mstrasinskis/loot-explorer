import { cn } from '../../lib/utils';

export type SegmentedOption<TValue extends string> = { value: TValue; label: string };

type SegmentedControlProps<TValue extends string> = {
  value: TValue;
  onChange: (value: TValue) => void;
  options: readonly SegmentedOption<TValue>[];
  /** Each button gets `${testIdPrefix}-mode-${value}`. */
  testIdPrefix: string;
  /** `bg-background` for the track on a muted surface, such as a card. */
  className?: string;
};

/** A row of buttons of which one is pressed: the modes of a field. */
export const SegmentedControl = <TValue extends string>({
  value,
  onChange,
  options,
  testIdPrefix,
  className,
}: SegmentedControlProps<TValue>) => (
  <div className={cn('inline-flex w-fit rounded-full bg-muted p-1', className)}>
    {options.map((option) => (
      <button
        key={option.value}
        type="button"
        aria-pressed={option.value === value}
        data-test-id={`${testIdPrefix}-mode-${option.value}`}
        onClick={() => onChange(option.value)}
        className={cn(
          'h-9 rounded-full px-3 text-base font-medium transition-colors duration-150',
          option.value === value ? 'bg-primary text-primary-foreground' : 'hover:bg-accent',
        )}
      >
        {option.label}
      </button>
    ))}
  </div>
);
