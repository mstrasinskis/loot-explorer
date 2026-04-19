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

const sanitizeTestIdPart = (value: string): string => value.replace(/[^a-z0-9]+/gi, '-').replace(/(^-|-$)/g, '').toLowerCase()

const FIELD_VARIANT_CLASSNAMES = {
  default: {
    root: 'space-y-3',
    header: 'flex flex-wrap items-center justify-between gap-3',
    eyebrow: 'block text-sm font-semibold text-slate-700 dark:text-slate-300',
    friendlyLabel: 'text-sm font-semibold text-slate-700 dark:text-slate-300',
    dateLabel: 'block text-sm font-semibold text-slate-700 dark:text-slate-300',
    input: 'theme-input block w-full rounded-xl p-2.5',
    buttonGroup: 'flex flex-wrap gap-2',
    button: 'rounded-xl border px-3 py-2 text-xs font-semibold transition-all',
  },
  soft: {
    root: 'space-y-4',
    header: 'flex flex-wrap items-center justify-between gap-3',
    eyebrow: 'theme-subtle-text block text-xs font-black uppercase tracking-widest',
    friendlyLabel: 'theme-heading text-sm font-bold',
    dateLabel: 'theme-subtle-text block text-xs font-black uppercase tracking-widest',
    input: 'theme-input-soft w-full rounded-2xl p-4 text-xs font-bold transition-all focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 dark:focus:bg-slate-900 dark:focus:ring-blue-950',
    buttonGroup: 'flex flex-wrap gap-2',
    button: 'rounded-2xl border px-3 py-2 text-xs font-black uppercase tracking-wide transition-all',
  },
  inline: {
    root: 'space-y-3',
    header: 'flex flex-wrap items-center justify-between gap-2',
    eyebrow: 'theme-subtle-text block text-[10px] font-bold uppercase tracking-wide',
    friendlyLabel: 'text-sm font-semibold text-slate-700 dark:text-slate-100',
    dateLabel: 'theme-subtle-text block text-[10px] font-bold uppercase tracking-wide',
    input: 'w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-700 outline-none transition focus:border-blue-400 focus:bg-white dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:focus:bg-slate-900',
    buttonGroup: 'flex flex-wrap gap-1.5',
    button: 'rounded-xl border px-2.5 py-2 text-[10px] font-bold uppercase tracking-wide transition-all',
  },
} as const

const ACTIVE_PRESET_BUTTON_CLASSNAME = 'border-blue-600 bg-blue-600 text-white shadow-sm'
const INACTIVE_PRESET_BUTTON_CLASSNAME = 'border-slate-200 bg-slate-50 text-slate-600 hover:border-slate-300 hover:bg-white hover:text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:border-slate-600 dark:hover:bg-slate-800 dark:hover:text-slate-100'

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
          <div className={classNames.buttonGroup} role="group" aria-label="Owned for presets">
            {OWNED_FOR_PRESET_DEFINITIONS.map((presetDefinition) => {
              const isSelected = presetDefinition.value === selectedOwnedForPreset
              return (
                <button
                  key={presetDefinition.value}
                  type="button"
                  data-test-id={`${testIdPrefix}-owned-for-option-${sanitizeTestIdPart(presetDefinition.value)}`}
                  aria-pressed={isSelected}
                  onClick={() => {
                    onChange({
                      purchaseDateInput: 'owned-for',
                      purchaseDate: toDateInputValue(getPurchaseDateTimestampForOwnedForPreset(presetDefinition.value)),
                    })
                  }}
                  className={`${classNames.button} ${isSelected ? ACTIVE_PRESET_BUTTON_CLASSNAME : INACTIVE_PRESET_BUTTON_CLASSNAME}`}
                >
                  {presetDefinition.buttonLabel}
                </button>
              )
            })}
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
