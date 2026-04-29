import React from 'react'

export type FieldValue = string | number

export type FieldBaseProps = {
  id?: string
  label?: React.ReactNode
  description?: React.ReactNode
  invalid?: boolean
  errorMessage?: React.ReactNode
  disabled?: boolean
  readOnly?: boolean
  required?: boolean
  autoFocus?: boolean
  onBlur?: () => void
  testId?: string
  className?: string
  labelClassName?: string
  descriptionClassName?: string
  errorClassName?: string
}

export type SelectFieldOption<TValue extends FieldValue> = {
  value: TValue
  label: React.ReactNode
  disabled?: boolean
}

export type ToggleOption<TValue extends FieldValue | boolean> = {
  value: TValue
  label: React.ReactNode
  testId?: string
}

type FieldShellProps = FieldBaseProps & {
  children: (fieldIds: { id: string; descriptionId?: string; errorId?: string }) => React.ReactNode
  labelMode?: 'label' | 'legend'
}

const DEFAULT_LABEL_CLASSNAME = 'block text-sm font-medium text-slate-700 dark:text-slate-300'
const DEFAULT_DESCRIPTION_CLASSNAME = 'mt-1 text-xs text-slate-500 dark:text-slate-400'
const DEFAULT_ERROR_CLASSNAME = 'mt-1 text-xs font-semibold text-red-600 dark:text-red-300'

const FieldShell: React.FC<FieldShellProps> = ({
  id,
  label,
  description,
  invalid = false,
  errorMessage,
  className,
  labelClassName = DEFAULT_LABEL_CLASSNAME,
  descriptionClassName = DEFAULT_DESCRIPTION_CLASSNAME,
  errorClassName = DEFAULT_ERROR_CLASSNAME,
  children,
  labelMode = 'label',
}) => {
  const generatedId = React.useId()
  const fieldId = id ?? generatedId
  const descriptionId = description ? `${fieldId}-description` : undefined
  const errorId = invalid && errorMessage ? `${fieldId}-error` : undefined
  const LabelTag = labelMode === 'legend' ? 'span' : 'label'
  const labelProps = labelMode === 'legend' ? {} : { htmlFor: fieldId }

  return (
    <div className={className}>
      {label && (
        <LabelTag {...labelProps} className={labelClassName}>
          {label}
        </LabelTag>
      )}
      {children({ id: fieldId, descriptionId, errorId })}
      {description && (
        <p id={descriptionId} className={descriptionClassName}>
          {description}
        </p>
      )}
      {invalid && errorMessage && (
        <p id={errorId} className={errorClassName}>
          {errorMessage}
        </p>
      )}
    </div>
  )
}

const getDescribedBy = (descriptionId?: string, errorId?: string): string | undefined => (
  [descriptionId, errorId].filter(Boolean).join(' ') || undefined
)

export type TextFieldProps = FieldBaseProps & {
  value: string
  onChange: (value: string) => void
  type?: 'text' | 'search' | 'password' | 'date' | 'datetime-local' | 'number'
  placeholder?: string
  autoComplete?: string
  inputMode?: 'none' | 'text' | 'tel' | 'url' | 'email' | 'numeric' | 'decimal' | 'search'
  min?: string | number
  max?: string | number
  step?: string | number
  multiline?: boolean
  rows?: number
  ariaLabel?: string
  controlClassName?: string
}

export const TextField: React.FC<TextFieldProps> = ({
  value,
  onChange,
  type = 'text',
  placeholder,
  autoComplete,
  inputMode,
  min,
  max,
  step,
  multiline = false,
  rows,
  ariaLabel,
  controlClassName,
  disabled,
  readOnly,
  required,
  autoFocus,
  onBlur,
  testId,
  invalid,
  ...baseProps
}) => (
  <FieldShell {...baseProps} invalid={invalid}>
    {({ id, descriptionId, errorId }) => {
      const sharedProps = {
        id,
        value,
        placeholder,
        autoComplete,
        disabled,
        readOnly,
        required,
        autoFocus,
        'aria-label': ariaLabel,
        'aria-invalid': invalid || undefined,
        'aria-describedby': getDescribedBy(descriptionId, errorId),
        'data-test-id': testId,
        className: controlClassName,
        onBlur,
      }

      return multiline ? (
        <textarea
          {...sharedProps}
          rows={rows}
          onChange={(event) => onChange(event.currentTarget.value)}
        />
      ) : (
        <input
          {...sharedProps}
          type={type}
          inputMode={inputMode}
          min={min}
          max={max}
          step={step}
          onChange={(event) => onChange(event.currentTarget.value)}
        />
      )
    }}
  </FieldShell>
)

export type SelectFieldProps<TValue extends FieldValue> = FieldBaseProps & {
  value: TValue
  onChange: (value: TValue) => void
  options: readonly SelectFieldOption<TValue>[]
  placeholder?: React.ReactNode
  ariaLabel?: string
  controlClassName?: string
}

export const SelectField = <TValue extends FieldValue,>({
  value,
  onChange,
  options,
  placeholder,
  ariaLabel,
  controlClassName,
  disabled,
  readOnly,
  required,
  autoFocus,
  onBlur,
  testId,
  invalid,
  ...baseProps
}: SelectFieldProps<TValue>) => (
  <FieldShell {...baseProps} invalid={invalid}>
    {({ id, descriptionId, errorId }) => (
      <select
        id={id}
        value={String(value)}
        disabled={disabled}
        required={required}
        autoFocus={autoFocus}
        aria-label={ariaLabel}
        aria-invalid={invalid || undefined}
        aria-describedby={getDescribedBy(descriptionId, errorId)}
        data-test-id={testId}
        className={controlClassName}
        onBlur={onBlur}
        onChange={(event) => {
          if (readOnly) {
            return
          }

          const selectedValue = event.currentTarget.value
          const selectedOption = options.find((option) => String(option.value) === selectedValue)
          if (selectedOption) {
            onChange(selectedOption.value)
          }
        }}
      >
        {placeholder && <option value="" disabled>{placeholder}</option>}
        {options.map((option) => (
          <option key={String(option.value)} value={String(option.value)} disabled={option.disabled}>
            {option.label}
          </option>
        ))}
      </select>
    )}
  </FieldShell>
)

export type TwoValueToggleProps<TValue extends FieldValue | boolean> = FieldBaseProps & {
  value: TValue
  onChange: (value: TValue) => void
  options: readonly [ToggleOption<TValue>, ToggleOption<TValue>]
  ariaLabel?: string
  groupClassName?: string
  buttonClassName?: string
  activeClassName?: string
  inactiveClassName?: string
}

export const TwoValueToggle = <TValue extends FieldValue | boolean,>({
  value,
  onChange,
  options,
  ariaLabel,
  groupClassName,
  buttonClassName = '',
  activeClassName = '',
  inactiveClassName = '',
  disabled,
  readOnly,
  testId,
  invalid,
  ...baseProps
}: TwoValueToggleProps<TValue>) => (
  <FieldShell {...baseProps} invalid={invalid} labelMode="legend">
    {({ descriptionId, errorId }) => (
      <div
        role="group"
        aria-label={ariaLabel}
        aria-invalid={invalid || undefined}
        aria-describedby={getDescribedBy(descriptionId, errorId)}
        data-test-id={testId}
        className={groupClassName}
      >
        {options.map((option) => {
          const isActive = Object.is(option.value, value)
          return (
            <button
              key={String(option.value)}
              type="button"
              data-test-id={option.testId}
              aria-pressed={isActive}
              disabled={disabled}
              onClick={() => {
                if (!readOnly) {
                  onChange(option.value)
                }
              }}
              className={`${buttonClassName} ${isActive ? activeClassName : inactiveClassName}`}
            >
              {option.label}
            </button>
          )
        })}
      </div>
    )}
  </FieldShell>
)

export type CheckboxFieldProps = FieldBaseProps & {
  value: boolean
  onChange: (value: boolean) => void
  controlClassName?: string
  labelContentClassName?: string
}

export const CheckboxField: React.FC<CheckboxFieldProps> = ({
  value,
  onChange,
  label,
  controlClassName,
  labelContentClassName,
  disabled,
  readOnly,
  required,
  autoFocus,
  onBlur,
  testId,
  invalid,
  className,
  description,
  errorMessage,
  descriptionClassName,
  errorClassName,
}) => {
  const generatedId = React.useId()
  const descriptionId = description ? `${generatedId}-description` : undefined
  const errorId = invalid && errorMessage ? `${generatedId}-error` : undefined

  return (
    <div>
      <label className={className}>
        <input
          id={generatedId}
          type="checkbox"
          checked={value}
          disabled={disabled}
          required={required}
          autoFocus={autoFocus}
          aria-invalid={invalid || undefined}
          aria-describedby={getDescribedBy(descriptionId, errorId)}
          data-test-id={testId}
          className={controlClassName}
          onBlur={onBlur}
          onChange={(event) => {
            if (!readOnly) {
              onChange(event.currentTarget.checked)
            }
          }}
        />
        {label && <span className={labelContentClassName}>{label}</span>}
      </label>
      {description && (
        <p id={descriptionId} className={descriptionClassName ?? DEFAULT_DESCRIPTION_CLASSNAME}>
          {description}
        </p>
      )}
      {invalid && errorMessage && (
        <p id={errorId} className={errorClassName ?? DEFAULT_ERROR_CLASSNAME}>
          {errorMessage}
        </p>
      )}
    </div>
  )
}

export type BooleanToggleFieldProps = FieldBaseProps & {
  value: boolean
  onChange: (value: boolean) => void
  ariaLabel?: string
  controlClassName?: string
  labelContent?: React.ReactNode
}

export const BooleanToggleField: React.FC<BooleanToggleFieldProps> = ({
  value,
  onChange,
  ariaLabel,
  controlClassName,
  labelContent,
  disabled,
  readOnly,
  testId,
  invalid,
  ...baseProps
}) => (
  <FieldShell {...baseProps} invalid={invalid}>
    {({ descriptionId, errorId }) => (
      <button
        type="button"
        role="switch"
        aria-checked={value}
        aria-label={ariaLabel}
        aria-invalid={invalid || undefined}
        aria-describedby={getDescribedBy(descriptionId, errorId)}
        data-test-id={testId}
        disabled={disabled}
        onClick={() => {
          if (!readOnly) {
            onChange(!value)
          }
        }}
        className={controlClassName}
      >
        {labelContent}
      </button>
    )}
  </FieldShell>
)

export type ColorSelectFieldProps<TColor extends FieldValue> = FieldBaseProps & {
  value: TColor
  onChange: (value: TColor) => void
  options: readonly TColor[]
  getOptionLabel?: (value: TColor) => string
  getOptionTestIdPart?: (value: TColor) => string
  renderOption: (value: TColor) => React.ReactNode
  optionClassName?: string
  selectedOptionClassName?: string
  unselectedOptionClassName?: string
  testIdPrefix: string
}

export const ColorSelectField = <TColor extends FieldValue,>({
  id,
  label,
  description,
  invalid = false,
  errorMessage,
  className,
  labelClassName = DEFAULT_LABEL_CLASSNAME,
  descriptionClassName = DEFAULT_DESCRIPTION_CLASSNAME,
  errorClassName = DEFAULT_ERROR_CLASSNAME,
  value,
  onChange,
  options,
  getOptionLabel = (option) => String(option),
  getOptionTestIdPart = (option) => String(option),
  renderOption,
  optionClassName = '',
  selectedOptionClassName = '',
  unselectedOptionClassName = '',
  testIdPrefix,
  disabled,
  readOnly,
  required,
}: ColorSelectFieldProps<TColor>) => {
  const generatedName = React.useId()
  const fieldId = id ?? generatedName
  const descriptionId = description ? `${fieldId}-description` : undefined
  const errorId = invalid && errorMessage ? `${fieldId}-error` : undefined

  return (
    <fieldset
      data-test-id={`${testIdPrefix}-color-input`}
      aria-invalid={invalid || undefined}
      aria-describedby={getDescribedBy(descriptionId, errorId)}
      disabled={disabled}
      className={className}
    >
      {label && <legend className={labelClassName}>{label}</legend>}
      <div className="flex flex-wrap">
        {options.map((option) => {
          const selected = Object.is(option, value)
          return (
            <label
              key={String(option)}
              title={getOptionLabel(option)}
              data-test-id={`${testIdPrefix}-color-option-${getOptionTestIdPart(option)}`}
              className={optionClassName}
            >
              <input
                type="radio"
                name={generatedName}
                value={String(option)}
                checked={selected}
                required={required}
                onChange={() => {
                  if (!readOnly) {
                    onChange(option)
                  }
                }}
                className="peer sr-only"
              />
              <span className={selected ? selectedOptionClassName : unselectedOptionClassName}>
                {renderOption(option)}
              </span>
            </label>
          )
        })}
      </div>
      {description && (
        <p id={descriptionId} className={descriptionClassName}>
          {description}
        </p>
      )}
      {invalid && errorMessage && (
        <p id={errorId} className={errorClassName}>
          {errorMessage}
        </p>
      )}
    </fieldset>
  )
}

const formatMoneyValue = (value: number | null): string => (
  value === null || !Number.isFinite(value) ? '' : String(value)
)

const parseMoneyValue = (value: string): number | null | undefined => {
  const trimmedValue = value.trim()
  if (trimmedValue === '') {
    return null
  }

  const parsedValue = Number(trimmedValue.replace(',', '.'))
  return Number.isFinite(parsedValue) ? parsedValue : undefined
}

export type MoneyNumberFieldProps = FieldBaseProps & {
  value: number | null
  onChange: (value: number | null) => void
  placeholder?: string
  min?: number
  max?: number
  step?: number
  controlClassName?: string
}

export const MoneyNumberField: React.FC<MoneyNumberFieldProps> = ({
  value,
  onChange,
  placeholder,
  min,
  max,
  step,
  controlClassName,
  disabled,
  readOnly,
  required,
  autoFocus,
  onBlur,
  testId,
  invalid,
  ...baseProps
}) => {
  const [draftValue, setDraftValue] = React.useState(() => formatMoneyValue(value))
  const isFocusedRef = React.useRef(false)

  React.useEffect(() => {
    if (!isFocusedRef.current) {
      setDraftValue(formatMoneyValue(value))
    }
  }, [value])

  return (
    <FieldShell {...baseProps} invalid={invalid}>
      {({ id, descriptionId, errorId }) => (
        <input
          id={id}
          type="text"
          inputMode="decimal"
          value={draftValue}
          placeholder={placeholder}
          disabled={disabled}
          readOnly={readOnly}
          required={required}
          autoFocus={autoFocus}
          aria-invalid={invalid || undefined}
          aria-describedby={getDescribedBy(descriptionId, errorId)}
          data-test-id={testId}
          className={controlClassName}
          onFocus={() => {
            isFocusedRef.current = true
          }}
          onBlur={() => {
            isFocusedRef.current = false
            const parsedValue = parseMoneyValue(draftValue)
            setDraftValue(parsedValue === undefined ? formatMoneyValue(value) : formatMoneyValue(parsedValue))
            onBlur?.()
          }}
          onChange={(event) => {
            const nextDraft = event.currentTarget.value
            setDraftValue(nextDraft)

            const parsedValue = parseMoneyValue(nextDraft)
            if (parsedValue === undefined) {
              return
            }

            const clampedValue = parsedValue === null
              ? null
              : Math.min(max ?? parsedValue, Math.max(min ?? parsedValue, parsedValue))
            onChange(clampedValue)
          }}
          step={step}
        />
      )}
    </FieldShell>
  )
}

export type SliderFieldProps = FieldBaseProps & {
  value: number
  onChange: (value: number) => void
  min: number
  max: number
  step?: number
  ariaLabel?: string
  controlClassName?: string
}

export const SliderField: React.FC<SliderFieldProps> = ({
  value,
  onChange,
  min,
  max,
  step = 1,
  ariaLabel,
  controlClassName,
  disabled,
  readOnly,
  autoFocus,
  onBlur,
  testId,
  invalid,
  ...baseProps
}) => (
  <FieldShell {...baseProps} invalid={invalid}>
    {({ id, descriptionId, errorId }) => (
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        disabled={disabled}
        autoFocus={autoFocus}
        aria-label={ariaLabel}
        aria-invalid={invalid || undefined}
        aria-describedby={getDescribedBy(descriptionId, errorId)}
        data-test-id={testId}
        className={controlClassName}
        onBlur={onBlur}
        onInput={(event) => {
          if (!readOnly) {
            onChange(Number(event.currentTarget.value))
          }
        }}
        onChange={(event) => {
          if (!readOnly) {
            onChange(Number(event.currentTarget.value))
          }
        }}
      />
    )}
  </FieldShell>
)
