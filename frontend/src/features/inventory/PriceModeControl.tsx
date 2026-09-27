import React from 'react';
import { cn } from '@/lib/utils';
import { MoneyNumberField } from '../../components/fields/MoneyNumberField';
import MoneyIcon from '../../components/MoneyIcon';

export type PriceMode = 'price' | 'upkeep';

export const deriveInitialPriceMode = (annualUpkeep: string): PriceMode =>
  (parseFloat(annualUpkeep) || 0) > 0 ? 'upkeep' : 'price';

const MODES: { value: PriceMode; label: string }[] = [
  { value: 'price', label: 'Price' },
  { value: 'upkeep', label: 'Upkeep' },
];

const getNullableNumber = (value: string): number | null => {
  if (value.trim() === '') return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
};

const getNumberInputValue = (value: number | null): string => (value === null ? '' : String(value));

type PriceModeControlProps = {
  purchasePrice: string;
  annualUpkeep: string;
  onPurchasePrice: (value: string) => void;
  onAnnualUpkeep: (value: string) => void;
  priceTestId?: string;
  upkeepTestId?: string;
};

const PriceModeControl: React.FC<PriceModeControlProps> = ({
  purchasePrice,
  annualUpkeep,
  onPurchasePrice,
  onAnnualUpkeep,
  priceTestId,
  upkeepTestId,
}) => {
  const [mode, setMode] = React.useState<PriceMode>(() => deriveInitialPriceMode(annualUpkeep));

  const handleModeChange = (next: PriceMode) => {
    setMode(next);
    if (next === 'price') {
      onAnnualUpkeep('0');
    }
  };

  return (
    <div className="space-y-2">
      <span className="block text-sm font-medium text-slate-700 dark:text-slate-300">Price</span>
      <div className="flex overflow-hidden rounded-lg border border-input">
        {MODES.map(({ value, label }) => (
          <button
            key={value}
            type="button"
            onClick={() => handleModeChange(value)}
            className={cn(
              'flex flex-1 items-center justify-center py-1.5 text-xs font-semibold uppercase tracking-wide transition-colors',
              mode === value
                ? 'bg-primary text-primary-foreground'
                : 'bg-background text-muted-foreground hover:bg-muted',
            )}
          >
            {label}
          </button>
        ))}
      </div>

      <MoneyNumberField
        label={<MoneyIcon />}
        step={0.01}
        min={0}
        value={getNullableNumber(purchasePrice)}
        onChange={(v) => onPurchasePrice(getNumberInputValue(v))}
        testId={priceTestId}
      />

      {mode === 'upkeep' && (
        <MoneyNumberField
          label={
            <span className="inline-flex items-center gap-1">
              Annual Upkeep <MoneyIcon />
            </span>
          }
          step={1}
          min={0}
          value={getNullableNumber(annualUpkeep)}
          onChange={(v) => onAnnualUpkeep(getNumberInputValue(v))}
          testId={upkeepTestId}
        />
      )}
    </div>
  );
};

export default PriceModeControl;
