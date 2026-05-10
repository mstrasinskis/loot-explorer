import type React from 'react';
import { cn } from '@/lib/utils';
import type { PurchaseDateInput } from '../../itemPurchaseDate';

const MODES: { value: PurchaseDateInput; label: string }[] = [
  { value: 'unknown', label: 'Unknown' },
  { value: 'owned-for', label: 'Approximate' },
  { value: 'date', label: 'Purchase Date' },
];

type PurchaseDateModeSwitchProps = {
  value: PurchaseDateInput;
  onChange: (value: PurchaseDateInput) => void;
  testIdPrefix: string;
};

const PurchaseDateModeSwitch: React.FC<PurchaseDateModeSwitchProps> = ({
  value,
  onChange,
  testIdPrefix,
}) => (
  <div className="flex overflow-hidden rounded-lg border border-input">
    {MODES.map((mode) => (
      <button
        key={mode.value}
        type="button"
        data-test-id={`${testIdPrefix}-mode-${mode.value}`}
        onClick={() => onChange(mode.value)}
        className={cn(
          'flex flex-1 items-center justify-center py-1.5 text-xs font-semibold uppercase tracking-wide transition-colors',
          value === mode.value
            ? 'bg-primary text-primary-foreground'
            : 'bg-background text-muted-foreground hover:bg-muted',
        )}
      >
        {mode.label}
      </button>
    ))}
  </div>
);

export default PurchaseDateModeSwitch;
