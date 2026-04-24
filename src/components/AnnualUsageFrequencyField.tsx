import React from 'react'
import {
  ANNUAL_USAGE_FREQUENCY_OPTIONS,
  DEFAULT_ANNUAL_USAGE_FREQUENCY,
  getAnnualUsageFrequencyLabel,
  normalizeAnnualUsageFrequency,
  type AnnualUsageFrequency,
} from '../annualUsageFrequency'

type AnnualUsageFrequencyFieldProps = {
  value: AnnualUsageFrequency
  onChange: (value: AnnualUsageFrequency) => void
  testIdPrefix: string
  control?: 'slider' | 'select'
  variant?: 'soft' | 'inline'
  label?: string
}

const FIELD_VARIANT_CLASSNAMES = {
  soft: {
    root: 'space-y-2',
    header: 'flex flex-wrap items-center justify-between gap-3',
    eyebrow: 'theme-subtle-text block text-xs font-black uppercase tracking-widest',
    friendlyLabel: 'theme-heading text-sm font-bold',
    slider: 'h-3 w-full cursor-pointer appearance-none rounded-full bg-slate-200 accent-blue-600 dark:bg-slate-700',
    select: 'theme-input-soft w-full rounded-2xl p-4 text-sm font-bold transition-all focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 dark:focus:bg-slate-900 dark:focus:ring-blue-950',
    sliderLabels: 'mt-2 flex justify-between gap-2 text-[10px] font-black uppercase tracking-wide text-slate-500 dark:text-slate-400',
  },
  inline: {
    root: 'space-y-2',
    header: 'flex flex-wrap items-center justify-between gap-2',
    eyebrow: 'theme-subtle-text block text-[10px] font-bold uppercase tracking-wide',
    friendlyLabel: 'text-sm font-semibold text-slate-700 dark:text-slate-100',
    slider: 'h-2 w-full cursor-pointer appearance-none rounded-full bg-slate-200 accent-blue-600 dark:bg-slate-700',
    select: 'w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-700 outline-none transition focus:border-blue-400 focus:bg-white dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:focus:bg-slate-900',
    sliderLabels: 'mt-2 flex justify-between gap-2 text-[9px] font-bold uppercase tracking-wide text-slate-500 dark:text-slate-400',
  },
} as const

const AnnualUsageFrequencyField: React.FC<AnnualUsageFrequencyFieldProps> = ({
  value,
  onChange,
  testIdPrefix,
  control = 'slider',
  variant = 'soft',
  label = 'Usage Frequency',
}) => {
  const classNames = FIELD_VARIANT_CLASSNAMES[variant]
  const normalizedValue = normalizeAnnualUsageFrequency(value)
  const selectedIndex = ANNUAL_USAGE_FREQUENCY_OPTIONS.findIndex((option) => option.value === normalizedValue)
  const selectedLabel = getAnnualUsageFrequencyLabel(normalizedValue)

  const updateByIndex = (index: number) => {
    onChange(ANNUAL_USAGE_FREQUENCY_OPTIONS[index]?.value ?? DEFAULT_ANNUAL_USAGE_FREQUENCY)
  }

  return (
    <div className={classNames.root}>
      <div className={classNames.header}>
        <span className={classNames.eyebrow}>{label}</span>
        {control === 'slider' && (
          <p data-test-id={`${testIdPrefix}-label`} className={classNames.friendlyLabel}>
            {selectedLabel}
          </p>
        )}
      </div>

      {control === 'slider' ? (
        <div>
          <input
            type="range"
            min={0}
            max={ANNUAL_USAGE_FREQUENCY_OPTIONS.length - 1}
            step={1}
            value={selectedIndex < 0 ? ANNUAL_USAGE_FREQUENCY_OPTIONS.length - 1 : selectedIndex}
            aria-label={label}
            data-test-id={`${testIdPrefix}-slider`}
            onInput={(event) => updateByIndex(Number((event.target as HTMLInputElement).value))}
            onChange={(event) => updateByIndex(Number(event.target.value))}
            className={classNames.slider}
          />
          <div className={classNames.sliderLabels} aria-hidden="true">
            <span>{ANNUAL_USAGE_FREQUENCY_OPTIONS[0]?.label}</span>
            <span>{ANNUAL_USAGE_FREQUENCY_OPTIONS[Math.floor((ANNUAL_USAGE_FREQUENCY_OPTIONS.length - 1) / 2)]?.label}</span>
            <span>{ANNUAL_USAGE_FREQUENCY_OPTIONS[ANNUAL_USAGE_FREQUENCY_OPTIONS.length - 1]?.label}</span>
          </div>
        </div>
      ) : (
        <select
          aria-label={label}
          data-test-id={`${testIdPrefix}-select`}
          value={normalizedValue.toString()}
          onChange={(event) => onChange(normalizeAnnualUsageFrequency(Number(event.target.value)))}
          className={classNames.select}
        >
          {ANNUAL_USAGE_FREQUENCY_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      )}
    </div>
  )
}

export default AnnualUsageFrequencyField
