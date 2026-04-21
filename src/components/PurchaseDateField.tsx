import React from 'react'
import PurchaseDateModeSwitch from './PurchaseDateModeSwitch'
import {
  DEFAULT_OWNED_FOR_PRESET,
  OWNED_FOR_PRESET_DEFINITIONS,
  getOwnedForPresetForPurchaseDate,
  getOwnedForPresetFriendlyLabel,
  getPurchaseDateTimestampForOwnedForPreset,
  type PurchaseDateInput,
} from '../itemPurchaseDate'
import { getTodayDateInputValue, parseDateInputValue, toDateInputValue } from '../utils/dateInputUtils'

type PurchaseDateFieldProps = {
  purchaseDateInput: PurchaseDateInput
  purchaseDate: string
  onChange: (updates: { purchaseDateInput: PurchaseDateInput; purchaseDate: string }) => void
  testIdPrefix: string
  variant?: 'default' | 'soft' | 'inline'
}

const FIELD_VARIANT_CLASSNAMES = {
  default: {
    root: 'space-y-3',
    header: 'flex flex-wrap items-center justify-between gap-3',
    eyebrow: 'block text-sm font-semibold text-slate-700 dark:text-slate-300',
    friendlyLabel: 'text-sm font-semibold text-slate-700 dark:text-slate-300',
    dateLabel: 'block text-sm font-semibold text-slate-700 dark:text-slate-300',
    input: 'theme-input block w-full rounded-xl p-2.5',
    slider: 'h-2 w-full cursor-pointer appearance-none rounded-full bg-slate-200 accent-blue-600 dark:bg-slate-700',
    sliderLabels: 'mt-2 flex justify-between gap-2 text-[10px] font-semibold text-slate-500 dark:text-slate-400',
  },
  soft: {
    root: 'space-y-4',
    header: 'flex flex-wrap items-center justify-between gap-3',
    eyebrow: 'theme-subtle-text block text-xs font-black uppercase tracking-widest',
    friendlyLabel: 'theme-heading text-sm font-bold',
    dateLabel: 'theme-subtle-text block text-xs font-black uppercase tracking-widest',
    input: 'theme-input-soft w-full rounded-2xl p-4 text-xs font-bold transition-all focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 dark:focus:bg-slate-900 dark:focus:ring-blue-950',
    slider: 'h-3 w-full cursor-pointer appearance-none rounded-full bg-slate-200 accent-blue-600 dark:bg-slate-700',
    sliderLabels: 'mt-2 flex justify-between gap-2 text-[10px] font-black uppercase tracking-wide text-slate-500 dark:text-slate-400',
  },
  inline: {
    root: 'space-y-3',
    header: 'flex flex-wrap items-center justify-between gap-2',
    eyebrow: 'theme-subtle-text block text-[10px] font-bold uppercase tracking-wide',
    friendlyLabel: 'text-sm font-semibold text-slate-700 dark:text-slate-100',
    dateLabel: 'theme-subtle-text block text-[10px] font-bold uppercase tracking-wide',
    input: 'w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-700 outline-none transition focus:border-blue-400 focus:bg-white dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:focus:bg-slate-900',
    slider: 'h-2 w-full cursor-pointer appearance-none rounded-full bg-slate-200 accent-blue-600 dark:bg-slate-700',
    sliderLabels: 'mt-2 flex justify-between gap-2 text-[9px] font-bold uppercase tracking-wide text-slate-500 dark:text-slate-400',
  },
} as const

const PurchaseDateField: React.FC<PurchaseDateFieldProps> = ({
  purchaseDateInput,
  purchaseDate,
  onChange,
  testIdPrefix,
  variant = 'default',
}) => {
  const classNames = FIELD_VARIANT_CLASSNAMES[variant]
  const parsedPurchaseDate = parseDateInputValue(purchaseDate)
  const selectedOwnedForPreset = Number.isNaN(parsedPurchaseDate)
    ? DEFAULT_OWNED_FOR_PRESET
    : getOwnedForPresetForPurchaseDate(parsedPurchaseDate)
  const selectedFriendlyLabel = getOwnedForPresetFriendlyLabel(selectedOwnedForPreset)
  const todayDateInputValue = getTodayDateInputValue()
  const selectedOwnedForPresetIndex = OWNED_FOR_PRESET_DEFINITIONS.findIndex(
    (presetDefinition) => presetDefinition.value === selectedOwnedForPreset,
  )

  const updateOwnedForPreset = (presetIndex: number) => {
    const presetDefinition = OWNED_FOR_PRESET_DEFINITIONS[presetIndex] ?? OWNED_FOR_PRESET_DEFINITIONS[0]
    onChange({
      purchaseDateInput: 'owned-for',
      purchaseDate: toDateInputValue(getPurchaseDateTimestampForOwnedForPreset(presetDefinition.value)),
    })
  }

  const handleModeChange = (nextMode: PurchaseDateInput) => {
    if (nextMode === purchaseDateInput) {
      return
    }

    if (nextMode === 'owned-for') {
      const nextPreset = Number.isNaN(parsedPurchaseDate)
        ? DEFAULT_OWNED_FOR_PRESET
        : getOwnedForPresetForPurchaseDate(parsedPurchaseDate)

      onChange({
        purchaseDateInput: 'owned-for',
        purchaseDate: toDateInputValue(getPurchaseDateTimestampForOwnedForPreset(nextPreset)),
      })
      return
    }

    onChange({
      purchaseDateInput: 'date',
      purchaseDate: Number.isNaN(parsedPurchaseDate) ? todayDateInputValue : purchaseDate,
    })
  }

  return (
    <div className={classNames.root}>
      <div className={classNames.header}>
        <span className={classNames.eyebrow}>Purchase Age</span>
        <PurchaseDateModeSwitch
          value={purchaseDateInput}
          onChange={handleModeChange}
          testIdPrefix={testIdPrefix}
          variant={variant}
        />
      </div>

      {purchaseDateInput === 'owned-for' ? (
        <div className="space-y-2">
          <p data-test-id={`${testIdPrefix}-owned-for-label`} className={classNames.friendlyLabel}>
            {selectedFriendlyLabel}
          </p>
          <div>
            <input
              type="range"
              min={0}
              max={OWNED_FOR_PRESET_DEFINITIONS.length - 1}
              step={1}
              value={selectedOwnedForPresetIndex < 0 ? 0 : selectedOwnedForPresetIndex}
              aria-label="Owned for presets"
              data-test-id={`${testIdPrefix}-owned-for-slider`}
              onInput={(event) => updateOwnedForPreset(Number((event.target as HTMLInputElement).value))}
              onChange={(event) => updateOwnedForPreset(Number(event.target.value))}
              className={classNames.slider}
            />
            <div className={classNames.sliderLabels} aria-hidden="true">
              <span>{OWNED_FOR_PRESET_DEFINITIONS[0]?.buttonLabel}</span>
              <span>{OWNED_FOR_PRESET_DEFINITIONS[Math.floor((OWNED_FOR_PRESET_DEFINITIONS.length - 1) / 2)]?.buttonLabel}</span>
              <span>{OWNED_FOR_PRESET_DEFINITIONS[OWNED_FOR_PRESET_DEFINITIONS.length - 1]?.buttonLabel}</span>
            </div>
          </div>
        </div>
      ) : (
        <label className="space-y-2">
          <span className={classNames.dateLabel}>Purchase Date</span>
          <input
            type="date"
            aria-label="Purchase Date"
            value={purchaseDate}
            max={todayDateInputValue}
            onChange={(event) => {
              onChange({
                purchaseDateInput: 'date',
                purchaseDate: event.target.value,
              })
            }}
            data-test-id={`${testIdPrefix}-input`}
            className={classNames.input}
          />
        </label>
      )}
    </div>
  )
}

export default PurchaseDateField
