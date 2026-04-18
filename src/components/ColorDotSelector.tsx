import React from 'react'
import { ITEM_COLORS, normalizeItemColor, toColorTestIdPart, type ItemColor } from '../itemColor'
import ColorSwatch from './ColorSwatch'

interface ColorDotSelectorProps {
  label: string
  name: string
  value: unknown
  onChange: (color: ItemColor) => void
  testIdPrefix: string
}

const ColorDotSelector: React.FC<ColorDotSelectorProps> = ({
  label,
  name,
  value,
  onChange,
  testIdPrefix,
}) => {
  const selectedColor = normalizeItemColor(value)

  return (
    <fieldset data-test-id={`${testIdPrefix}-color-input`} className="space-y-2">
      <legend className="theme-subtle-text block text-xs font-black uppercase tracking-widest">
        {label}
      </legend>
      <div className="flex flex-wrap">
        {ITEM_COLORS.map((color) => (
          <label
            key={color}
            title={color}
            data-test-id={`${testIdPrefix}-color-option-${toColorTestIdPart(color)}`}
            className="cursor-pointer"
          >
            <input
              type="radio"
              name={name}
              value={color}
              checked={selectedColor === color}
              onChange={() => onChange(color)}
              className="peer sr-only"
            />
            <span className="inline-flex rounded-full border border-transparent p-0.5 transition-all peer-focus-visible:ring-2 peer-focus-visible:ring-blue-300 peer-checked:border-blue-500 peer-checked:ring-2 peer-checked:ring-blue-200 dark:peer-checked:ring-blue-900">
              <ColorSwatch color={color} className="h-6 w-6" />
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}

export default ColorDotSelector
