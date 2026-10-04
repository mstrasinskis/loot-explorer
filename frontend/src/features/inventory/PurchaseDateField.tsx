import React from 'react';
import PurchaseDateModeSwitch from './PurchaseDateModeSwitch';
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
import { SliderField } from '../../components/fields/SliderField';
import { TextField } from '../../components/fields/TextField';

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
      <PurchaseDateModeSwitch
        value={mode}
        onChange={handleModeChange}
        testIdPrefix={testIdPrefix}
      />

      {mode === 'unknown' ? null : mode === 'owned-for' ? (
        <>
          <p
            data-test-id={`${testIdPrefix}-owned-for-label`}
            className="text-sm font-medium text-slate-700 dark:text-slate-100"
          >
            {selectedFriendlyLabel}
          </p>
          <div>
            <SliderField
              min={0}
              max={OWNED_FOR_PRESET_DEFINITIONS.length - 1}
              step={1}
              value={selectedOwnedForPresetIndex < 0 ? 0 : selectedOwnedForPresetIndex}
              ariaLabel="Owned for presets"
              testId={`${testIdPrefix}-owned-for-slider`}
              onChange={updateOwnedForPreset}
            />
            <div
              className="mt-2 flex justify-between gap-2 text-[10px] text-slate-500 dark:text-slate-400"
              aria-hidden="true"
            >
              <span>{OWNED_FOR_PRESET_DEFINITIONS[0]?.buttonLabel}</span>
              <span>
                {
                  OWNED_FOR_PRESET_DEFINITIONS[
                    Math.floor((OWNED_FOR_PRESET_DEFINITIONS.length - 1) / 2)
                  ]?.buttonLabel
                }
              </span>
              <span>
                {OWNED_FOR_PRESET_DEFINITIONS[OWNED_FOR_PRESET_DEFINITIONS.length - 1]?.buttonLabel}
              </span>
            </div>
          </div>
        </>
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
