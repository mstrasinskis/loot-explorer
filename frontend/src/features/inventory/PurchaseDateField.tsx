import React from 'react';
import { OptionSlider } from '../../components/fields/OptionSlider';
import { SegmentedControl, type SegmentedOption } from '../../components/fields/SegmentedControl';
import {
  DEFAULT_OWNED_FOR_PRESET,
  OWNED_FOR_PRESET_DEFINITIONS,
  getOwnedForPresetForPurchaseDate,
  getOwnedForPresetFriendlyLabel,
  getPurchaseDateTimestampForOwnedForPreset,
  type PurchaseDateMode,
} from '../../item/itemPurchaseDate';
import {
  getTodayDateInputValue,
  parseDateInputValue,
  toDateInputValue,
} from '../../utils/dateInputUtils';
import { TextField } from '../../components/fields/TextField';

const MODES: SegmentedOption<PurchaseDateMode>[] = [
  { value: 'unknown', label: 'Unknown' },
  { value: 'owned-for', label: 'Approximate' },
  { value: 'date', label: 'Purchase Date' },
];

const OWNED_FOR_LABELS = OWNED_FOR_PRESET_DEFINITIONS.map((preset) => preset.buttonLabel);

type PurchaseDateFieldProps = {
  // The date input's value, empty while the date is unknown
  value: string;
  onChange: (value: string) => void;
  testIdPrefix: string;
};

// The mode is the field's own state, because the item stores only the date. A known date
// therefore opens as a date, however it was entered.
const PurchaseDateField: React.FC<PurchaseDateFieldProps> = ({ value, onChange, testIdPrefix }) => {
  const [mode, setMode] = React.useState<PurchaseDateMode>(value ? 'date' : 'unknown');
  const parsedPurchaseDate = parseDateInputValue(value);
  const selectedOwnedForPreset = Number.isNaN(parsedPurchaseDate)
    ? DEFAULT_OWNED_FOR_PRESET
    : getOwnedForPresetForPurchaseDate(parsedPurchaseDate);
  const selectedFriendlyLabel = getOwnedForPresetFriendlyLabel(selectedOwnedForPreset);
  const todayDateInputValue = getTodayDateInputValue();
  const selectedOwnedForPresetIndex = OWNED_FOR_PRESET_DEFINITIONS.findIndex(
    (presetDefinition) => presetDefinition.value === selectedOwnedForPreset,
  );

  const updateOwnedForPreset = (presetIndex: number) => {
    const presetDefinition =
      OWNED_FOR_PRESET_DEFINITIONS[presetIndex] ?? OWNED_FOR_PRESET_DEFINITIONS[0];
    onChange(toDateInputValue(getPurchaseDateTimestampForOwnedForPreset(presetDefinition.value)));
  };

  const handleModeChange = (nextMode: PurchaseDateMode) => {
    if (nextMode === mode) {
      return;
    }
    setMode(nextMode);

    if (nextMode === 'unknown') {
      onChange('');
      return;
    }

    if (nextMode === 'owned-for') {
      const nextPreset = Number.isNaN(parsedPurchaseDate)
        ? DEFAULT_OWNED_FOR_PRESET
        : getOwnedForPresetForPurchaseDate(parsedPurchaseDate);

      onChange(toDateInputValue(getPurchaseDateTimestampForOwnedForPreset(nextPreset)));
      return;
    }

    onChange(Number.isNaN(parsedPurchaseDate) ? todayDateInputValue : value);
  };

  return (
    <div className="flex flex-col gap-2">
      <span className="text-sm font-medium text-slate-700 dark:text-slate-300">Owned since</span>
      <SegmentedControl
        value={mode}
        onChange={handleModeChange}
        options={MODES}
        testIdPrefix={testIdPrefix}
      />

      {mode === 'unknown' ? null : mode === 'owned-for' ? (
        <OptionSlider
          options={OWNED_FOR_LABELS}
          index={selectedOwnedForPresetIndex < 0 ? 0 : selectedOwnedForPresetIndex}
          onChange={updateOwnedForPreset}
          label={selectedFriendlyLabel}
          ariaLabel="Owned for presets"
          testIdPrefix={`${testIdPrefix}-owned-for`}
        />
      ) : (
        <TextField
          type="date"
          ariaLabel="Purchase Date"
          value={value}
          max={todayDateInputValue}
          onChange={onChange}
          testId={`${testIdPrefix}-input`}
        />
      )}
    </div>
  );
};

export default PurchaseDateField;
