import { cn } from '../../lib/utils';

export type SegmentedOption<TValue extends string> = { value: TValue; label: string };

type SegmentedControlProps<TValue extends string> = {
  value: TValue;
  onChange: (value: TValue) => void;
  options: readonly SegmentedOption<TValue>[];
  /** Each button gets `${testIdPrefix}-mode-${value}`. */
  testIdPrefix: string;
};

/** A row of buttons of which one is pressed: the modes of a field. */
export const SegmentedControl = <TValue extends string>({
  value,
  onChange,
  options,
  testIdPrefix,
}: SegmentedControlProps<TValue>) => (
  <div className="flex overflow-hidden rounded-lg border border-input">
    {options.map((option) => (
      <button
        key={option.value}
        type="button"
        aria-pressed={option.value === value}
        data-test-id={`${testIdPrefix}-mode-${option.value}`}
        onClick={() => onChange(option.value)}
        className={cn(
          'flex flex-1 items-center justify-center py-1.5 text-xs font-semibold uppercase tracking-wide transition-colors',
          option.value === value
            ? 'bg-primary text-primary-foreground'
            : 'bg-background text-muted-foreground hover:bg-muted',
        )}
      >
        {option.label}
      </button>
    ))}
  </div>
);
