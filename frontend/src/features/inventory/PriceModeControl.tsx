import React from 'react';
import { Gift } from 'lucide-react';
import { cn } from '@/lib/utils';
import { MoneyNumberField } from '../../components/fields/MoneyNumberField';
import { getNullableNumber, getNumberInputValue } from './sections/sectionEditUtils';
import MoneyIcon from '../../components/MoneyIcon';

export type PriceMode = 'present' | 'price' | 'upkeep';

export const deriveInitialPriceMode = (isPresent: boolean, annualUpkeep: string): PriceMode => {
  if (isPresent) return 'present';
  if ((parseFloat(annualUpkeep) || 0) > 0) return 'upkeep';
  return 'price';
};

const MODES: { value: PriceMode; label: string; icon?: React.ReactNode }[] = [
  { value: 'present', label: 'Present', icon: <Gift className="size-3 shrink-0" /> },
  { value: 'price', label: 'Price' },
  { value: 'upkeep', label: 'Upkeep' },
];

type PriceModeControlProps = {
  isPresent: boolean;
  purchasePrice: string;
  annualUpkeep: string;
  onIsPresent: (value: boolean) => void;
  onPurchasePrice: (value: string) => void;
  onAnnualUpkeep: (value: string) => void;
  priceTestId?: string;
  upkeepTestId?: string;
};

const PriceModeControl: React.FC<PriceModeControlProps> = ({
  isPresent,
  purchasePrice,
  annualUpkeep,
  onIsPresent,
  onPurchasePrice,
  onAnnualUpkeep,
  priceTestId,
  upkeepTestId,
}) => {
  const [mode, setMode] = React.useState<PriceMode>(() =>
    deriveInitialPriceMode(isPresent, annualUpkeep),
  );

  const handleModeChange = (next: PriceMode) => {
    setMode(next);
    if (next === 'present') {
      onIsPresent(true);
    } else {
      onIsPresent(false);
      if (next === 'price') {
        onAnnualUpkeep('0');
      }
    }
  };

  return (
    <div className="space-y-2">
      <span className="block text-sm font-medium text-slate-700 dark:text-slate-300">Price</span>
      <div className="flex overflow-hidden rounded-lg border border-input">
        {MODES.map(({ value, label, icon }) => (
          <button
            key={value}
            type="button"
            onClick={() => handleModeChange(value)}
            className={cn(
              'flex flex-1 items-center justify-center gap-1.5 py-1.5 text-xs font-semibold uppercase tracking-wide transition-colors',
              mode === value
                ? 'bg-primary text-primary-foreground'
                : 'bg-background text-muted-foreground hover:bg-muted',
            )}
          >
            {icon}
            {label}
          </button>
        ))}
      </div>

      {mode === 'price' && (
        <MoneyNumberField
          label={<MoneyIcon />}
          step={0.01}
          min={0}
          value={getNullableNumber(purchasePrice)}
          onChange={(v) => onPurchasePrice(getNumberInputValue(v))}
          testId={priceTestId}
        />
      )}

      {mode === 'upkeep' && (
        <>
          <MoneyNumberField
            label={<MoneyIcon />}
            step={0.01}
            min={0}
            value={getNullableNumber(purchasePrice)}
            onChange={(v) => onPurchasePrice(getNumberInputValue(v))}
            testId={priceTestId}
          />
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
        </>
      )}
    </div>
  );
};

export default PriceModeControl;
