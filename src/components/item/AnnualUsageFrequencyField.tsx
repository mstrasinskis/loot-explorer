import React from 'react'
import {
  ANNUAL_USAGE_FREQUENCY_OPTIONS,
  DEFAULT_ANNUAL_USAGE_FREQUENCY,
  getAnnualUsageFrequencyLabel,
  normalizeAnnualUsageFrequency,
  type AnnualUsageFrequency,
} from '../../annualUsageFrequency'
import { SelectField } from '../fields/SelectField'
import { SliderField } from '../fields/SliderField'

type AnnualUsageFrequencyFieldProps = {
  value: AnnualUsageFrequency
  onChange: (value: AnnualUsageFrequency) => void
  testIdPrefix: string
  control?: 'slider' | 'select'
  label?: string
  disabled?: boolean
  readOnly?: boolean
  invalid?: boolean
  errorMessage?: string
}

const AnnualUsageFrequencyField: React.FC<AnnualUsageFrequencyFieldProps> = ({
  value,
  onChange,
  testIdPrefix,
  control = 'slider',
  label = 'Usage Frequency',
  disabled,
  readOnly,
  invalid,
  errorMessage,
}) => {
  const normalizedValue = normalizeAnnualUsageFrequency(value)
  const selectedIndex = ANNUAL_USAGE_FREQUENCY_OPTIONS.findIndex((option) => option.value === normalizedValue)
  const selectedLabel = getAnnualUsageFrequencyLabel(normalizedValue)

  const updateByIndex = (index: number) => {
    onChange(ANNUAL_USAGE_FREQUENCY_OPTIONS[index]?.value ?? DEFAULT_ANNUAL_USAGE_FREQUENCY)
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-medium text-slate-700 dark:text-slate-300">{label}</span>
        {control === 'slider' && (
          <p data-test-id={`${testIdPrefix}-label`} className="text-sm font-medium text-slate-700 dark:text-slate-100">
            {selectedLabel}
          </p>
        )}
      </div>

      {control === 'slider' ? (
        <div>
          <SliderField
            min={0}
            max={ANNUAL_USAGE_FREQUENCY_OPTIONS.length - 1}
            step={1}
            value={selectedIndex < 0 ? ANNUAL_USAGE_FREQUENCY_OPTIONS.length - 1 : selectedIndex}
            ariaLabel={label}
            testId={`${testIdPrefix}-slider`}
            onChange={updateByIndex}
            disabled={disabled}
            readOnly={readOnly}
            invalid={invalid}
            errorMessage={errorMessage}
          />
          <div className="mt-2 flex justify-between gap-2 text-[10px] text-slate-500 dark:text-slate-400" aria-hidden="true">
            <span>{ANNUAL_USAGE_FREQUENCY_OPTIONS[0]?.label}</span>
            <span>{ANNUAL_USAGE_FREQUENCY_OPTIONS[Math.floor((ANNUAL_USAGE_FREQUENCY_OPTIONS.length - 1) / 2)]?.label}</span>
            <span>{ANNUAL_USAGE_FREQUENCY_OPTIONS[ANNUAL_USAGE_FREQUENCY_OPTIONS.length - 1]?.label}</span>
          </div>
        </div>
      ) : (
        <SelectField
          ariaLabel={label}
          testId={`${testIdPrefix}-select`}
          value={normalizedValue}
          onChange={(nextValue) => onChange(normalizeAnnualUsageFrequency(nextValue))}
          options={ANNUAL_USAGE_FREQUENCY_OPTIONS}
          disabled={disabled}
          readOnly={readOnly}
          invalid={invalid}
          errorMessage={errorMessage}
        />
      )}
    </div>
  )
}

export default AnnualUsageFrequencyField
