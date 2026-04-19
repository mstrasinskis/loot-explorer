import React from 'react'
import type { PurchaseDateInput } from '../itemPurchaseDate'

type PurchaseDateModeSwitchProps = {
  value: PurchaseDateInput
  onChange: (value: PurchaseDateInput) => void
  testIdPrefix: string
  variant?: 'default' | 'soft' | 'inline'
}

const SWITCHER_VARIANT_CLASSNAMES = {
  default: {
    group: 'inline-flex rounded-xl border border-slate-200 bg-slate-50 p-1 dark:border-slate-700 dark:bg-slate-900',
    button: 'rounded-lg px-3 py-1.5 text-xs font-semibold uppercase tracking-wide transition-all',
  },
  soft: {
    group: 'inline-flex rounded-2xl border border-slate-200 bg-slate-50 p-1 dark:border-slate-700 dark:bg-slate-900',
    button: 'rounded-xl px-4 py-2 text-xs font-black uppercase tracking-wide transition-all',
  },
  inline: {
    group: 'inline-flex rounded-xl border border-slate-200 bg-slate-50 p-1 dark:border-slate-700 dark:bg-slate-950',
    button: 'rounded-lg px-3 py-1.5 text-[10px] font-bold uppercase tracking-wide transition-all',
  },
} as const

const ACTIVE_BUTTON_CLASSNAME = 'bg-white text-slate-900 shadow-sm dark:bg-slate-800 dark:text-slate-50'
const INACTIVE_BUTTON_CLASSNAME = 'text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-100'

const PurchaseDateModeSwitch: React.FC<PurchaseDateModeSwitchProps> = ({
  value,
  onChange,
  testIdPrefix,
  variant = 'default',
}) => {
  const classNames = SWITCHER_VARIANT_CLASSNAMES[variant]

  return (
    <div className={classNames.group} role="group" aria-label="Purchase date input mode">
      <button
        type="button"
        data-test-id={`${testIdPrefix}-mode-owned-for`}
        aria-pressed={value === 'owned-for'}
        onClick={() => onChange('owned-for')}
        className={`${classNames.button} ${value === 'owned-for' ? ACTIVE_BUTTON_CLASSNAME : INACTIVE_BUTTON_CLASSNAME}`}
      >
        Owned For
      </button>
      <button
        type="button"
        data-test-id={`${testIdPrefix}-mode-date`}
        aria-pressed={value === 'date'}
        onClick={() => onChange('date')}
        className={`${classNames.button} ${value === 'date' ? ACTIVE_BUTTON_CLASSNAME : INACTIVE_BUTTON_CLASSNAME}`}
      >
        Purchase Date
      </button>
    </div>
  )
}

export default PurchaseDateModeSwitch
