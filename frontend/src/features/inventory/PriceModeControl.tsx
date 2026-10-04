import React from 'react';
import { SegmentedControl, type SegmentedOption } from '../../components/fields/SegmentedControl';
import { TextField } from '../../components/fields/TextField';
import MoneyIcon from '../../components/MoneyIcon';

type PriceMode = 'price' | 'upkeep';

const MODES: SegmentedOption<PriceMode>[] = [
  { value: 'price', label: 'Price' },
  { value: 'upkeep', label: 'Upkeep' },
];

type PriceModeControlProps = {
  /** The inputs' text, as the draft keeps it. */
  purchasePrice: string;
  annualUpkeep: string;
  onPurchasePrice: (value: string) => void;
  onAnnualUpkeep: (value: string) => void;
  /** The price input gets `${testIdPrefix}-input` and the upkeep input `${testIdPrefix}-upkeep-input`. */
  testIdPrefix: string;
};

// The mode is the control's own state, because the item stores only the upkeep. An item with
// one opens in upkeep mode.
const PriceModeControl: React.FC<PriceModeControlProps> = ({
  purchasePrice,
  annualUpkeep,
  onPurchasePrice,
  onAnnualUpkeep,
  testIdPrefix,
}) => {
  const [mode, setMode] = React.useState<PriceMode>(() =>
    Number(annualUpkeep) > 0 ? 'upkeep' : 'price',
  );

  const handleModeChange = (next: PriceMode) => {
    setMode(next);
    if (next === 'price') onAnnualUpkeep('');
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

      <TextField
        label={<MoneyIcon />}
        type="number"
        min={0}
        step="0.01"
        value={purchasePrice}
        onChange={onPurchasePrice}
        testId={`${testIdPrefix}-input`}
      />

      {mode === 'upkeep' && (
        <TextField
          label={
            <span className="inline-flex items-center gap-1">
              Annual Upkeep <MoneyIcon />
            </span>
          }
          type="number"
          min={0}
          step="1"
          value={annualUpkeep}
          onChange={onAnnualUpkeep}
          testId={`${testIdPrefix}-upkeep-input`}
        />
      )}
    </div>
  );
};

export default PriceModeControl;
