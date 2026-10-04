import React from 'react';
import { MoneyNumberField } from '../../components/fields/MoneyNumberField';
import { SegmentedControl, type SegmentedOption } from '../../components/fields/SegmentedControl';
import MoneyIcon from '../../components/MoneyIcon';

type PriceMode = 'price' | 'upkeep';

const deriveInitialPriceMode = (annualUpkeep: string): PriceMode =>
  (parseFloat(annualUpkeep) || 0) > 0 ? 'upkeep' : 'price';

const MODES: SegmentedOption<PriceMode>[] = [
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
  /** The price input gets `${testIdPrefix}-input` and the upkeep input `${testIdPrefix}-upkeep-input`. */
  testIdPrefix: string;
};

const PriceModeControl: React.FC<PriceModeControlProps> = ({
  purchasePrice,
  annualUpkeep,
  onPurchasePrice,
  onAnnualUpkeep,
  testIdPrefix,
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
      <SegmentedControl
        value={mode}
        onChange={handleModeChange}
        options={MODES}
        testIdPrefix={testIdPrefix}
      />

      <MoneyNumberField
        label={<MoneyIcon />}
        step={0.01}
        min={0}
        value={getNullableNumber(purchasePrice)}
        onChange={(v) => onPurchasePrice(getNumberInputValue(v))}
        testId={`${testIdPrefix}-input`}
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
          testId={`${testIdPrefix}-upkeep-input`}
        />
      )}
    </div>
  );
};

export default PriceModeControl;
